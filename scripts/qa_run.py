#!/usr/bin/env python3
"""Install a freshly built APK on a device, drive it, collect evidence, write a report.

Drivers
  maestro : the real thing, used in CI. Runs the flow files unchanged.
  adb     : fallback for devices Maestro's driver cannot attach to (e.g. TinyDroid).
            Interprets the same flow files, so the flows are the single source of truth.

Honesty rules, enforced here and re-checked by verify_run.py:
  * every flow file in the flow directory must produce a result; a flow that did not
    run is reported did_not_run and the run FAILS - it never counts as passed;
  * a command this driver cannot execute is unsupported and FAILS its flow;
  * an assertion that could not find its element FAILS;
  * a crash of the app under test in logcat FAILS the run even if every flow passed;
  * exit 0 only when all of that holds; 2 means infrastructure (device/apk), not a pass.

Usage
  qa_run.py --config apps/tune13.json --driver adb --out runs/2026-12-29T1200 [--device SERIAL]
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time, xml.etree.ElementTree as ET

try:
    import yaml
except ImportError:
    yaml = None

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------- adb plumbing
class Adb:
    def __init__(self, serial=None, adb="adb"):
        self.adb = adb
        self.serial = serial

    def _cmd(self, args):
        cmd = [self.adb] + (["-s", self.serial] if self.serial else []) + args
        return cmd

    def run(self, args, timeout=120, binary=False):
        p = subprocess.run(self._cmd(args), capture_output=True, timeout=timeout)
        if binary:
            return p.returncode, p.stdout, p.stderr
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")

    def shell(self, *args, timeout=120):
        return self.run(["shell"] + list(args), timeout=timeout)

    def screenshot(self, path):
        rc, out, err = self.run(["exec-out", "screencap", "-p"], binary=True)
        if rc != 0 or not out.startswith(PNG_MAGIC):
            raise RuntimeError("screencap failed: rc=%s err=%s" % (rc, err[:200]))
        with open(path, "wb") as f:
            f.write(out)
        return path

    def foreground(self):
        rc, out, _ = self.shell("dumpsys", "window")
        for line in out.splitlines():
            if "mCurrentFocus" in line:
                m = re.search(r"([\w.]+)/([\w.$]+)", line)
                if m:
                    return m.group(1), m.group(2)
        return None, None

    def dump_ui(self, tmp="/sdcard/qa-ui.xml"):
        self.shell("uiautomator", "dump", tmp)
        rc, out, err = self.run(["exec-out", "cat", tmp])
        if rc != 0 or "<hierarchy" not in out:
            return ""
        return out


def parse_nodes(xml_text):
    nodes = []
    if not xml_text.strip():
        return nodes
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return nodes
    for n in root.iter("node"):
        nums = [int(v) for v in re.findall(r"\d+", n.get("bounds", ""))]
        if len(nums) != 4:
            continue
        x1, y1, x2, y2 = nums
        nodes.append({
            "text": n.get("text", ""), "desc": n.get("content-desc", ""),
            "rid": n.get("resource-id", ""), "cls": n.get("class", ""),
            "clickable": n.get("clickable") == "true",
            "cx": (x1 + x2) // 2, "cy": (y1 + y2) // 2,
            "box": [x1, y1, x2, y2],
        })
    return nodes


def find_node(nodes, text=None, rid=None):
    """Exact match first, then case-insensitive, then substring. Clickable preferred."""
    def pick(pred):
        hits = [n for n in nodes if pred(n)]
        return sorted(hits, key=lambda n: (not n["clickable"],))[0] if hits else None
    if rid:
        return pick(lambda n: n["rid"] == rid or n["rid"].endswith("/" + rid))
    if text is not None:
        for pred in (lambda n: n["text"] == text or n["desc"] == text,
                     lambda n: n["text"].lower() == text.lower() or n["desc"].lower() == text.lower(),
                     lambda n: text.lower() in n["text"].lower() or text.lower() in n["desc"].lower()):
            hit = pick(pred)
            if hit:
                return hit
    return None


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- adb driver
class AdbDriver:
    name = "adb"
    SUPPORTED = {"launchApp", "tapOn", "inputText", "assertVisible", "assertNotVisible",
                 "takeScreenshot", "back", "hideKeyboard", "waitForAnimationToEnd",
                 "extendedWaitUntil", "stopApp"}

    def __init__(self, adb, outdir, config, log):
        self.adb, self.outdir, self.config, self.log = adb, outdir, config, log
        self.shots = os.path.join(outdir, "screenshots")
        os.makedirs(self.shots, exist_ok=True)

    # -- helpers
    def settle(self, seconds=1.0):
        time.sleep(seconds)

    def wait_for_text(self, text, timeout=15.0, want=True):
        deadline = time.time() + timeout
        last = []
        while time.time() < deadline:
            last = parse_nodes(self.adb.dump_ui())
            hit = find_node(last, text=text)
            if (hit is not None) == want:
                return True, hit, last
            time.sleep(0.7)
        return False, None, last

    def shot(self, name):
        path = os.path.join(self.shots, "%s.png" % re.sub(r"[^\w.-]", "_", name))
        self.adb.screenshot(path)
        return path

    # -- commands
    def do_launchApp(self, opts, ctx):
        opts = opts or {}
        pkg, act = self.config["package"], self.config["activity"]
        if opts.get("clearState"):
            rc, out, err = self.adb.shell("pm", "clear", pkg)
            ctx["detail"] += "pm clear rc=%s %s; " % (rc, out.strip()[:40])
        if opts.get("stopApp"):
            self.adb.shell("am", "force-stop", pkg)
        rc, out, err = self.adb.shell("am", "start", "-W", "-n", "%s/%s" % (pkg, act), timeout=180)
        if rc != 0 or "Error" in out or "Exception" in out:
            return "failed", "am start failed: %s %s" % (out.strip()[:300], err.strip()[:200])
        deadline = time.time() + self.config.get("launch_wait_seconds", 25)
        while time.time() < deadline:
            fpkg, _ = self.adb.foreground()
            if fpkg == pkg:
                self.settle(2.0)
                return "passed", "launched, foreground=%s" % fpkg
            time.sleep(0.8)
        return "failed", "app never came to foreground (am start said: %s)" % out.strip()[:160]

    def do_stopApp(self, opts, ctx):
        self.adb.shell("am", "force-stop", self.config["package"])
        return "passed", "force-stopped"

    def do_tapOn(self, opts, ctx):
        optional = bool(isinstance(opts, dict) and opts.get("optional"))
        nodes = parse_nodes(self.adb.dump_ui())
        before = self.shot("before-" + ctx["shot_prefix"])
        target = None
        if isinstance(opts, str):
            target = find_node(nodes, text=opts)
        elif isinstance(opts, dict):
            if opts.get("point"):
                pct = [float(v.strip().rstrip("%")) for v in str(opts["point"]).split(",")]
                w, h = self._size()
                target = {"cx": int(pct[0] * w / 100), "cy": int(pct[1] * h / 100), "text": "<point>"}
            elif opts.get("id"):
                target = find_node(nodes, rid=opts["id"])
            elif opts.get("text"):
                target = find_node(nodes, text=opts["text"])
        if not target:
            if optional:
                return "skipped_optional", "not present, optional: %s" % json.dumps(opts)[:80]
            return "failed", "element not found: %s" % json.dumps(opts)[:120]
        self.adb.shell("input", "tap", str(target["cx"]), str(target["cy"]))
        self.settle(float(opts.get("settle", 1.2)) if isinstance(opts, dict) else 1.2)
        after = self.shot("after-" + ctx["shot_prefix"])
        ctx["screen_changed"] = md5(before) != md5(after)
        label = target.get("text") or target.get("desc") or json.dumps(opts)[:40]
        return "passed", "tapped %r at %s,%s screen_changed=%s" % (
            label[:40], target["cx"], target["cy"], ctx["screen_changed"])

    def do_inputText(self, text, ctx):
        escaped = str(text).replace(" ", "%s")
        rc, out, err = self.adb.shell("input", "text", escaped)
        self.settle(0.8)
        if rc != 0:
            return "failed", "input text rc=%s %s" % (rc, err[:120])
        nodes = parse_nodes(self.adb.dump_ui())
        found = any(str(text) in n["text"] for n in nodes)
        if not found:
            return "failed", "typed %r but no field shows it (nothing was focused?)" % text
        return "passed", "typed %r into the focused field" % text

    def do_assertVisible(self, text, ctx):
        ok, hit, _ = self.wait_for_text(text, timeout=15)
        if not ok:
            return "failed", "not visible after 15s: %r" % text
        ctx["shot_prefix"] = re.sub(r"[^\w.-]", "_", str(text))[:40]
        return "passed", "visible: %r" % text

    def do_assertNotVisible(self, text, ctx):
        ok, hit, _ = self.wait_for_text(text, timeout=6, want=False)
        if not ok:
            return "failed", "still visible: %r" % text
        return "passed", "not visible: %r" % text

    def do_takeScreenshot(self, name, ctx):
        path = self.shot(name)
        size = os.path.getsize(path)
        if size < 1024:
            return "failed", "screenshot too small (%s bytes)" % size
        ctx["screenshots"].append(path)
        return "passed", os.path.basename(path)

    def do_back(self, opts, ctx):
        self.adb.shell("input", "keyevent", "4")
        self.settle(1.2)
        return "passed", "back pressed"

    def do_hideKeyboard(self, opts, ctx):
        self.adb.shell("input", "keyevent", "111")
        self.settle(0.6)
        return "passed", "keyboard dismissed"

    def do_waitForAnimationToEnd(self, opts, ctx):
        self.settle(1.5)
        return "passed", "waited 1.5s"

    def do_extendedWaitUntil(self, opts, ctx):
        opts = opts or {}
        if "visible" in opts:
            ok, _, _ = self.wait_for_text(opts["visible"], timeout=float(opts.get("timeout", 15000)) / 1000.0)
            return ("passed" if ok else "failed"), "visible=%r within %sms" % (opts["visible"], opts.get("timeout", 15000))
        return "unsupported", "extendedWaitUntil without 'visible'"

    def _size(self):
        rc, out, _ = self.adb.shell("wm", "size")
        m = re.search(r"(\d+)x(\d+)", out)
        return (int(m.group(1)), int(m.group(2))) if m else (1080, 1920)

    def run_flow(self, flow_path):
        name = os.path.splitext(os.path.basename(flow_path))[0]
        with open(flow_path) as f:
            docs = list(yaml.safe_load_all(f))
        header = docs[0] if docs and isinstance(docs[0], dict) else {}
        cmds = docs[1] if len(docs) > 1 else []
        if not header.get("appId"):
            return {"flow": name, "status": "failed",
                    "steps": [{"cmd": "<header>", "status": "failed",
                               "detail": "flow has no appId header; not a Maestro flow"}],
                    "screenshots": [], "screen_changed": None}
        results, ctx = [], {"shot_prefix": "step", "screenshots": [], "detail": "",
                            "screen_changed": None}
        for i, item in enumerate(cmds or []):
            if isinstance(item, dict):
                cmd, arg = next(iter(item.items()))
            else:
                cmd, arg = str(item), None
            ctx["detail"] = ""
            ctx["screen_changed"] = None
            if cmd not in self.SUPPORTED:
                status, detail = "unsupported", "driver '%s' cannot run '%s' - not counted as passed" % (self.name, cmd)
            else:
                fn = getattr(self, "do_" + cmd, None)
                try:
                    status, detail = fn(arg, ctx) if fn.__code__.co_argcount == 3 else fn(arg)
                except TypeError:
                    status, detail = fn(arg, ctx)
                except Exception as e:  # a driver bug must fail the step, never pass it
                    status, detail = "failed", "driver error: %r" % e
            results.append({"step": i + 1, "cmd": cmd, "arg": json.dumps(arg)[:200] if arg is not None else None,
                            "status": status, "detail": detail,
                            "screen_changed": ctx["screen_changed"]})
            self.log("  %2d %-18s %-9s %s" % (i + 1, cmd, status, detail[:110]))
            if status in ("failed", "unsupported"):
                break
        bad = [r for r in results if r["status"] in ("failed", "unsupported")]
        status = "failed" if bad else "passed"
        return {"flow": name, "status": status, "steps": results,
                "screenshots": ctx["screenshots"], "screen_changed": None}


# ---------------------------------------------------------------- maestro driver
class MaestroDriver:
    name = "maestro"

    def __init__(self, adb, outdir, config, log):
        self.adb, self.outdir, self.config, self.log = adb, outdir, config, log

    def run_flow(self, flow_path):
        raise RuntimeError("single-flow mode is not used; MaestroDriver runs the directory")

    def run_dir(self, flow_dir):
        junit = os.path.join(self.outdir, "maestro-junit.xml")
        debug = os.path.join(self.outdir, "maestro-debug")
        env = dict(os.environ)
        if os.environ.get("QA_MAESTRO_BIN"):
            env["PATH"] = os.path.dirname(os.environ["QA_MAESTRO_BIN"]) + os.pathsep + env.get("PATH", "")
        cmd = [shutil.which("maestro", path=env.get("PATH")) or "maestro", "test", flow_dir,
               "--format", "junit", "--output", junit, "--debug-output", debug]
        if self.adb.serial:
            cmd += ["--device", self.adb.serial]
        self.log("$ " + " ".join(cmd))
        p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=3600)
        with open(os.path.join(self.outdir, "maestro.log"), "w") as f:
            f.write(p.stdout + "\n--- stderr ---\n" + p.stderr)
        results = {}
        if os.path.exists(junit):
            names = self._flow_names(flow_dir)
            for case in ET.parse(junit).getroot().iter("testcase"):
                raw = (case.get("classname") or case.get("name") or "").split(".")[-1]
                # Maestro names a testcase after the flow's `name:` header, which
                # need not be the file name; a result filed under the header alone
                # was being dropped as did_not_run on Cairo run 53127913019.
                flow = names.get(raw, raw)
                failed = any(child.tag in ("failure", "error") for child in case)
                status = "failed" if failed else "passed"
                detail = (case.findtext("failure") or "")[:500] if failed else ""
                results[flow] = {
                    "flow": flow, "status": status,
                    "steps": self._steps_of(flow, status, detail),
                    "screenshots": [],
                    "detail": detail,
                }
        self._keep_screenshots(results, debug)
        return results

    def _flow_names(self, flow_dir):
        """Every name a flow file can be reported under, mapped to its file stem.

        The stem is what the rest of the harness keys on, and the `name:` header is
        what Maestro's junit reports, so both map to the stem.
        """
        m = {}
        try:
            entries = sorted(os.listdir(flow_dir))
        except OSError as e:
            self.log("  (cannot list flows in %s: %r)" % (flow_dir, e))
            return m
        for f in entries:
            if not f.endswith(".yaml"):
                continue
            stem = os.path.splitext(f)[0]
            m[stem] = stem
            try:
                with open(os.path.join(flow_dir, f)) as fh:
                    docs = list(yaml.safe_load_all(fh))
                if docs and isinstance(docs[0], dict) and docs[0].get("name"):
                    m[str(docs[0]["name"])] = stem
            except Exception as e:
                self.log("  (cannot read the name of %s: %r)" % (f, e))
        return m

    def _steps_of(self, flow, status, detail):
        """The commands a flow ran, with Maestro's own verdict as their status.

        Maestro reports one result per flow, not per command, and it stops a flow
        at its first failure - so a flow it calls passed ran every command in its
        file and passed them. The command list therefore comes from the flow file
        and the verdict from Maestro's junit; this driver never invents a status.
        An empty list stays empty, and verify_run.py treats a passed flow with no
        steps as a failure rather than as a pass.
        """
        path = os.path.normpath(os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", self.config["flows"], flow + ".yaml"))
        cmds = []
        try:
            with open(path) as f:
                docs = list(yaml.safe_load_all(f))
            if len(docs) > 1 and isinstance(docs[1], list):
                cmds = docs[1]
        except Exception as e:
            self.log("  (no step list for %s: %r)" % (flow, e))
        steps = []
        for i, item in enumerate(cmds):
            if isinstance(item, dict):
                cmd, arg = next(iter(item.items()))
            else:
                cmd, arg = str(item), None
            steps.append({"step": i + 1, "cmd": cmd,
                          "arg": json.dumps(arg)[:200] if arg is not None else None,
                          "status": status,
                          "detail": detail or ("maestro reported the flow %s" % status),
                          "source": "maestro-flow"})
        return steps

    def _keep_screenshots(self, results, debug):
        """Keep the pictures Maestro took next to the record.

        A file is attached to a flow only when its own path names that flow, so
        the record never claims a picture belongs to a flow it did not come from.
        Anything else still travels in the artifact, unattached.
        """
        if not os.path.isdir(debug):
            return
        dest = os.path.join(self.outdir, "screenshots")
        os.makedirs(dest, exist_ok=True)
        for root, _dirs, files in os.walk(debug):
            for name in sorted(files):
                if not name.lower().endswith(".png"):
                    continue
                src = os.path.join(root, name)
                try:
                    if os.path.getsize(src) < 1024:
                        continue
                    keep = os.path.join(dest, (os.path.basename(root) or "maestro") + "-" + name)
                    shutil.copyfile(src, keep)
                except OSError as e:
                    self.log("  (screenshot not kept: %r)" % e)
                    continue
                for flow, rec in results.items():
                    if flow and flow in src:
                        rec["screenshots"].append(keep)
                        break


# ---------------------------------------------------------------- run
def log(msg):
    print(msg, flush=True)


def crash_scan(logcat_text, pkg):
    hits = []
    lines = logcat_text.splitlines()
    for i, line in enumerate(lines):
        if "FATAL EXCEPTION" in line or ("ANR in " in line and pkg in line) or "am_crash" in line:
            hits.append("\n".join(lines[max(0, i - 1):i + 8]))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--driver", choices=["adb", "maestro"], default="maestro")
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default=os.environ.get("ANDROID_SERIAL"))
    ap.add_argument("--apk", default=None)
    ap.add_argument("--flow", action="append", default=None, help="limit to these flow files")
    ap.add_argument("--maestro-bin", default=None)
    ap.add_argument("--profile", default=None,
                    help="profiles/<name>.json: device settings applied before the run "
                         "(dark mode, locale, rotation, animations)")
    args = ap.parse_args()

    if yaml is None:
        log("PyYAML missing: pip install pyyaml (stdlib-only boxes need it for flows)")
        return 2

    config = json.load(open(args.config))
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    adb = Adb(args.device)
    driver = AdbDriver(adb, outdir, config, log) if args.driver == "adb" else MaestroDriver(adb, outdir, config, log)

    run = {"app": config.get("app"), "package": config["package"], "driver": args.driver,
           "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "out": outdir,
           "flows": [], "planned_flows": [], "crash": None, "device": {}, "apk": {},
           "infra_error": None}

    # -- device
    rc, out, err = adb.run(["get-state"])
    if rc != 0 or "device" not in out:
        run["infra_error"] = "no device: %s %s" % (out.strip(), err.strip())
    else:
        _, sdk, _ = adb.shell("getprop", "ro.build.version.sdk")
        _, rel, _ = adb.shell("getprop", "ro.build.version.release")
        _, model, _ = adb.shell("getprop", "ro.product.model")
        run["device"] = {"serial": args.device or "<default>", "sdk": sdk.strip(),
                         "release": rel.strip(), "model": model.strip()}

    # -- device profile: the settings a real phone has, applied before anything runs
    run["profile"] = None
    if args.profile and not run["infra_error"]:
        path = args.profile
        if not os.path.exists(path):
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "profiles", args.profile + ".json")
        path = os.path.normpath(path)
        if not os.path.exists(path):
            run["infra_error"] = "profile not found: %s" % args.profile
        else:
            prof = json.load(open(path))
            applied, failed = [], []
            for cmd in prof.get("commands", []):
                rc, out, err = adb.shell(*cmd)
                rec = {"cmd": " ".join(cmd), "rc": rc, "out": (out + err).strip()[:200]}
                applied.append(rec)
                if rc != 0:
                    failed.append(rec)
            run["profile"] = {"label": prof.get("label"), "file": os.path.basename(path),
                              "applied": applied, "failed": failed}
            log("profile: %s (%d commands, %d failed)" % (prof.get("label"), len(applied), len(failed)))
            if failed:
                run["infra_error"] = "profile %s could not be applied: %s" % (
                    args.profile, failed[0]["cmd"])

    # -- apk
    apk = args.apk or config.get("apk")
    if apk and not run["infra_error"]:
        if not os.path.exists(apk):
            run["infra_error"] = "APK not found: %s" % apk
        else:
            run["apk"] = {"path": apk, "bytes": os.path.getsize(apk), "sha256": hashlib.sha256(open(apk, "rb").read()).hexdigest()}
            log("installing %s (%d bytes)" % (apk, run["apk"]["bytes"]))
            rc, out, err = adb.run(["install", "-r", "-g", apk], timeout=900)
            run["apk"]["install_output"] = (out + err).strip()[-500:]
            if rc != 0 or "Success" not in out:
                run["infra_error"] = "install failed: %s" % run["apk"]["install_output"]

    flow_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", config["flows"])
    flow_dir = os.path.normpath(flow_dir)
    flows = args.flow or sorted(os.path.join(flow_dir, f) for f in os.listdir(flow_dir) if f.endswith(".yaml"))
    run["planned_flows"] = [os.path.splitext(os.path.basename(f))[0] for f in flows]

    if not run["infra_error"]:
        adb.shell("logcat", "-c")
        if args.driver == "maestro":
            got = driver.run_dir(flow_dir)
            run["flows"] = [got.get(os.path.splitext(os.path.basename(f))[0],
                                    {"flow": os.path.splitext(os.path.basename(f))[0],
                                     "status": "did_not_run", "steps": [], "screenshots": [],
                                     "detail": "flow file present, no result in maestro junit"}) for f in flows]
        else:
            for f in flows:
                log("flow: %s" % os.path.basename(f))
                run["flows"].append(driver.run_flow(f))

    # -- evidence
    rc, logcat, _ = adb.run(["logcat", "-d", "-v", "time"], timeout=180)
    with open(os.path.join(outdir, "logcat.txt"), "w") as f:
        f.write(logcat)
    crashes = crash_scan(logcat, config["package"])
    run["crash"] = {"found": bool(crashes), "excerpt": crashes[:3]}
    try:
        final = os.path.join(outdir, "screenshots", "final.png")
        os.makedirs(os.path.dirname(final), exist_ok=True)
        adb.screenshot(final)
        run["final_screenshot"] = final
    except Exception as e:
        run["final_screenshot"] = None
        log("final screenshot failed: %r" % e)

    # -- verdict
    statuses = [f["status"] for f in run["flows"]]
    if run["infra_error"]:
        verdict = "infrastructure_error"
    elif not run["flows"] or len(run["flows"]) != len(run["planned_flows"]):
        verdict = "failed"
    elif any(s != "passed" for s in statuses) or run["crash"]["found"]:
        verdict = "failed"
    else:
        verdict = "passed"
    run["verdict"] = verdict
    run["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    with open(os.path.join(outdir, "run.json"), "w") as f:
        json.dump(run, f, indent=2)

    write_report(run, outdir)
    # The job log is the first place anyone looks, and the artifact needs a
    # session to open; so the reason a flow failed is printed here too.
    for f in run["flows"]:
        detail = (f.get("detail") or "").strip().replace("\n", " ")[:400]
        log("flow %s: %s%s" % (f["flow"], f["status"], (" - " + detail) if detail else ""))
    if run["crash"]["found"]:
        log("crash in logcat: %s" % run["crash"]["excerpt"][0].replace("\n", " ")[:400])
    log("\nverdict: %s  (%d/%d flows passed)" % (
        verdict, sum(1 for s in statuses if s == "passed"), len(run["planned_flows"])))
    return 0 if verdict == "passed" else (2 if verdict == "infrastructure_error" else 1)


def write_report(run, outdir):
    rel = lambda p: os.path.relpath(p, outdir) if p else "-"
    lines = ["# UI test run: %s" % run["app"], "",
             "- verdict: **%s**" % run["verdict"],
             "- driver: %s" % run["driver"],
             "- device: %s (Android %s, API %s)" % (run["device"].get("model", "?"),
                                                   run["device"].get("release", "?"), run["device"].get("sdk", "?")),
             "- apk: %s (%s bytes, sha256 %s)" % (os.path.basename(run["apk"].get("path", "-")),
                                                 run["apk"].get("bytes", "?"), run["apk"].get("sha256", "?")[:16]),
             "- started: %s   finished: %s" % (run["started_at"], run["finished_at"])]
    if run.get("profile"):
        lines.append("- device profile: %s (%s)" % (run["profile"]["label"], run["profile"]["file"]))
    lines.append("")
    if run["infra_error"]:
        lines += ["## Infrastructure error", "", "```", run["infra_error"][:1000], "```", ""]
    lines += ["## Flows", "", "| flow | status | steps passed |", "|---|---|---|"]
    for f in run["flows"]:
        passed = sum(1 for s in f["steps"] if s["status"] == "passed")
        lines.append("| %s | %s | %d/%d |" % (f["flow"], f["status"], passed, len(f["steps"])))
    missing = set(run["planned_flows"]) - {f["flow"] for f in run["flows"]}
    for m in sorted(missing):
        lines.append("| %s | did_not_run | 0/0 |" % m)
    lines.append("")
    for f in run["flows"]:
        if f["steps"]:
            lines += ["### %s (%s)" % (f["flow"], f["status"]), ""]
            for s in f["steps"]:
                mark = {"passed": "ok", "failed": "FAIL", "unsupported": "UNSUPPORTED",
                        "skipped_optional": "skipped"}.get(s["status"], s["status"])
                lines.append("- `%s` %s - %s" % (s["cmd"], mark, s["detail"]))
            lines.append("")
    lines += ["## Crash scan", "", "found: %s" % run["crash"]["found"]]
    if run["crash"]["found"]:
        lines += ["", "```"] + run["crash"]["excerpt"][0].splitlines()[:12] + ["```"]
    shots = [s for f in run["flows"] for s in f.get("screenshots", [])]
    if run.get("final_screenshot"):
        shots.append(run["final_screenshot"])
    if shots:
        lines += ["", "## Screenshots", ""]
        for s in shots:
            lines.append("![%s](%s)" % (os.path.basename(s), rel(s)))
    lines += ["", "## Files", "", "- `run.json` - machine record of every step",
              "- `logcat.txt` - full device log from install to verdict",
              "- `screenshots/` - before/after of every tap, plus the final screen", ""]
    with open(os.path.join(outdir, "report.md"), "w") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main())

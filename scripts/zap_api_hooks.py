"""Official ZAP scan hooks: bounded requests and verifiable full-scan progress."""

import json
import logging
from pathlib import Path
import re
import time


# The official action mounts GITHUB_WORKSPACE here. ZAP loads hooks into a bare
# ModuleType without __file__, so do not derive this path from module metadata.
STATE_FILE = Path("/zap/wrk/zap-api-state.json")
STATE = {
    "schemaVersion": 2, "active_complete": False, "passive_complete": False,
    "scan_complete": False, "last_progress": None, "request_timeout_seconds": None,
    "native_scan_limit_minutes": None, "native_rule_limit_minutes": None,
    "fail_rules": None, "warn_rules": None, "pass_rules": None,
    "response_code_counts": None, "response_stats_error": None,
}
CLIENT = None


def save_state():
    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(STATE, indent=2), encoding="utf-8")
    temporary.replace(STATE_FILE)


def require_unlimited_native_scan(zap):
    """A native duration limit can return 100% after truncation; reject that policy."""
    STATE["native_scan_limit_minutes"] = int(zap.ascan.option_max_scan_duration_in_mins)
    STATE["native_rule_limit_minutes"] = int(zap.ascan.option_max_rule_duration_in_mins)
    save_state()
    if STATE["native_scan_limit_minutes"] != 0 or STATE["native_rule_limit_minutes"] != 0:
        raise RuntimeError("Native ZAP scan/rule time limits cannot establish complete validation.")


def record_response_stats(zap, baseurl):
    """Preserve findings while independently measuring interference from throttling."""
    STATE["response_code_counts"] = None
    STATE["response_stats_error"] = None
    try:
        raw = zap.stats.site_stats(baseurl, "stats.code.")
    except Exception:
        STATE["response_stats_error"] = "unavailable"
        save_state()
        return
    # ZAP 2.17.1 SiteStatsApiResponse is {site: [{key: numeric_count}]};
    # the official Python site_stats method unwraps the outer site key only.
    if type(raw) is not list or len(raw) != 1 or type(raw[0]) is not dict:
        STATE["response_stats_error"] = "invalid"
        save_state()
        return
    counts = {}
    for key, value in raw[0].items():
        if type(key) is not str or not re.fullmatch(r"stats\.code\.[1-5][0-9]{2}", key) or type(value) is not int or value < 0:
            STATE["response_stats_error"] = "invalid"
            save_state()
            return
        counts[key.removeprefix("stats.code.")] = value
    if sum(counts.values()) <= 0:
        STATE["response_stats_error"] = "unobserved"
    else:
        STATE["response_code_counts"] = dict(sorted(counts.items()))
    save_state()


class SafeProgress(logging.Handler):
    """Expose only numeric scan progress, without HTTP/API debug payloads."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.last_logged = 0.0

    def emit(self, record):
        match = re.fullmatch(r"Active Scan progress %: ([0-9]+)", record.getMessage())
        if not match or not 0 <= int(match.group(1)) <= 100:
            return
        STATE["last_progress"] = int(match.group(1))
        save_state()
        now = time.monotonic()
        if now - self.last_logged >= 30:
            print(f"ZAP active-scan progress: {STATE['last_progress']}%", flush=True)
            self.last_logged = now


def zap_started(zap, target):
    global CLIENT
    CLIENT = zap
    save_state()
    if zap.network.set_connection_timeout(10) != "OK" or int(zap.network.get_connection_timeout) != 10:
        raise RuntimeError("ZAP did not confirm the required 10-second connection/read timeout.")
    STATE["request_timeout_seconds"] = 10
    if zap.stats.option_in_memory_enabled != "true":
        raise RuntimeError("ZAP in-memory response statistics must be enabled for verifiable scan coverage.")
    require_unlimited_native_scan(zap)
    logger = logging.getLogger()
    for handler in logger.handlers:
        handler.setLevel(logging.WARNING)
    logger.setLevel(logging.DEBUG)
    logger.addHandler(SafeProgress())
    print("ZAP requests use a 10-second read/connect timeout; full active scanning remains enabled.", flush=True)
    return zap, target


def zap_active_scan(zap, target, policy):
    require_unlimited_native_scan(zap)
    print("ZAP active scan started; progress will be recorded without HTTP debug content.", flush=True)
    return zap, target, policy


def zap_active_scan_wrap(unused):
    require_unlimited_native_scan(CLIENT)
    STATE["active_complete"] = True
    STATE["last_progress"] = 100
    save_state()
    print("ZAP active scan completed.", flush=True)


def zap_get_alerts(zap, baseurl, ignore_scan_rules, out_of_scope_dict):
    if int(zap.pscan.records_to_scan) != 0:
        raise RuntimeError("ZAP passive analysis is incomplete; a successful report cannot be claimed.")
    STATE["passive_complete"] = True
    # Do not interrupt alert/report generation if telemetry fails: preserve the
    # scanner's real findings, then let the summary fail the coverage contract.
    record_response_stats(zap, baseurl)
    save_state()
    return zap, baseurl, ignore_scan_rules, out_of_scope_dict


def zap_pre_shutdown(zap):
    require_unlimited_native_scan(zap)
    STATE["scan_complete"] = STATE["active_complete"] and STATE["passive_complete"]
    save_state()


def pre_exit(fail_count, warn_count, pass_count):
    for name, count in (("fail_rules", fail_count), ("warn_rules", warn_count), ("pass_rules", pass_count)):
        if type(count) is not int or count < 0:
            raise RuntimeError("ZAP returned invalid rule counts.")
        STATE[name] = count
    save_state()

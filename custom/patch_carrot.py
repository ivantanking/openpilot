import re
from pathlib import Path

def patch_file(filepath: str, name: str, transform_fn):
    p = Path(filepath)
    if not p.exists():
        print(f"[SKIP] {name}: 找不到檔案 {filepath}")
        return
    orig = p.read_text(encoding="utf-8")
    updated = transform_fn(orig)
    if updated != orig:
        p.write_text(updated, encoding="utf-8")
        print(f"[OK] {name}: 補丁套用成功")
    else:
        print(f"[WARN/UNCHANGED] {name}: 目標字串未變更或上游已內建")

def patch_launch_env(txt: str) -> str:
    fix_git = 'git -C /data/openpilot config --replace-all remote.origin.fetch "+refs/heads/my-carrot:refs/remotes/origin/my-carrot" 2>/dev/null || true'
    if fix_git not in txt:
        txt = txt.rstrip() + "\n" + fix_git + "\n"

    fix_power = "export AM_POWER_LIMIT=130"
    if "export AM_POWER_LIMIT=" in txt:
        txt = re.sub(r"export AM_POWER_LIMIT=\d+", fix_power, txt)
    else:
        txt = txt.rstrip() + "\n" + fix_power + "\n"

    fix_usb = "sudo sh -c 'for f in /sys/bus/usb/devices/*/power/control; do echo on > \"$f\" 2>/dev/null; done; for f in /sys/bus/usb/devices/*/power/autosuspend; do echo -1 > \"$f\" 2>/dev/null; done' 2>/dev/null || true"
    if "power/autosuspend" not in txt:
        txt = txt.rstrip() + "\n" + fix_usb + "\n"
    return txt

def patch_dm(txt: str) -> str:
    txt = re.sub(r"(self\._VISION_POLICY_ALERT_1_TIMEOUT\s*=\s*)\d+\.", r"\g<1>580.", txt)
    txt = re.sub(r"(self\._VISION_POLICY_ALERT_2_TIMEOUT\s*=\s*)\d+\.", r"\g<1>590.", txt)
    txt = re.sub(r"(self\._VISION_POLICY_ALERT_3_TIMEOUT\s*=\s*)\d+\.", r"\g<1>600.", txt)
    return txt

def patch_egpu_recovery(txt: str) -> str:
    t1 = "(isinstance(error, TimeoutError) and str(error) == 'precompiled eGPU worker timed out'))"
    r1 = "(isinstance(error, TimeoutError) and str(error) == 'precompiled eGPU worker timed out') or\n          'RuntimeError: AMD failed with 1' in str(error))"
    if t1 in txt and "RuntimeError: AMD failed with 1" not in txt:
        txt = txt.replace(t1, r1, 1)

    t2 = "if available < max(2 * 1024**3, 2 * path.stat().st_size + 512 * 1024**2):"
    r2 = "if available < max(1050 * 1024**2, path.stat().st_size + 300 * 1024**2):"
    if t2 in txt:
        txt = txt.replace(t2, r2, 1)
    return txt

def patch_modeld(txt: str) -> str:
    txt = re.sub(r"^USBGPU_MODEL_LOAD_TIMEOUT\s*=\s*\d+", "USBGPU_MODEL_LOAD_TIMEOUT = 25", txt, flags=re.M)
    if "UsbgpuStartupFailed" in txt:
        return txt

    old_b = "\n".join([
        "  egpu_recovery = None",
        "  internal_needs_reset = False",
        "  if usbgpu_model_loaded and precompiled:",
        "    from openpilot.selfdrive.modeld.egpu_recovery import EgpuRecovery",
        "    try:",
        "      egpu_recovery = EgpuRecovery(usbgpu_pkl_path, vipc_client_main.width, vipc_client_main.height)",
        "    except Exception:",
        "      cloudlog.exception('eGPU background recovery unavailable')"
    ])

    new_b = "\n".join([
        "  egpu_recovery = None",
        "  internal_needs_reset = False",
        "  if USBGPU and (usbgpu_model_loaded or params.get_bool(\"UsbgpuStartupFailed\")):",
        "    from openpilot.selfdrive.modeld.egpu_recovery import EgpuRecovery",
        "    try:",
        "      egpu_recovery = EgpuRecovery(usbgpu_pkl_path, vipc_client_main.width, vipc_client_main.height)",
        "      if not usbgpu_model_loaded:",
        "        egpu_recovery.failed(RuntimeError(\"AMD failed with 1\"))",
        "    except Exception:",
        "      cloudlog.exception('eGPU background recovery unavailable')"
    ])

    if old_b in txt:
        txt = txt.replace(old_b, new_b, 1)
    return txt

if __name__ == "__main__":
    patch_file("launch_env.sh", "0 & 2 & 3.5. launch_env 設定", patch_launch_env)
    patch_file("openpilot/selfdrive/monitoring/policy.py", "1. 駕駛監控超時", patch_dm)
    patch_file("openpilot/selfdrive/modeld/egpu_power.py", "2. egpu_power.py 功耗上限 130", lambda t: re.sub(r"('AM_POWER_LIMIT'\s*:\s*)'\d+'", r"\g<1>'130'", t))
    patch_file("openpilot/selfdrive/modeld/fill_model_msg.py", "3. 相機掉幀容錯", lambda t: t.replace("vipc_dropped_frames < 1", "vipc_dropped_frames < 3"))
    patch_file("openpilot/selfdrive/modeld/sunny_runner.py", "3.5 推論超時放寬至 2.5s", lambda t: re.sub(r"(INFERENCE_TIMEOUT\s*=\s*)\d+(\.\d+)?", r"\g<1>2.5", t))
    patch_file("openpilot/selfdrive/modeld/egpu_recovery.py", "4. eGPU 背景恢復修正", patch_egpu_recovery)
    patch_file("openpilot/selfdrive/modeld/modeld.py", "4.1 modeld 開機失敗背景恢復", patch_modeld)

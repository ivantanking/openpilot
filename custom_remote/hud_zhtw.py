import pathlib, re

# 自動判斷目前位於倉庫根目錄（GitHub Actions）或系統絕對路徑（車機）
rel_base = pathlib.Path("openpilot/selfdrive/carrot/cluster")
abs_base = pathlib.Path("/data/openpilot/openpilot/selfdrive/carrot/cluster")
base = rel_base if rel_base.exists() else abs_base

replacements = {
    "주행리포트": "行車報告", "주행 요약": "行程摘要", "평균속도": "平均速度",
    "최고속도": "最高速度", "자동주행": "自動駕駛", "최대가속": "最大加速",
    "최대감속": "最大減速", "급가속": "急加速", "급감속": "急煞車",
    "급코너": "急轉彎", "디바이스 설치각": "裝置安裝角度", "연비": "節能",
    "안전": "安全", "일반": "一般", "고속": "運動", "내비게이션": "導航",
    "다음": "下一個", "구간": "區間", "평균": "平均", "경로": "路徑",
    "연결됨": "已連線", "연결 대기": "等待連線", "경로 이탈": "偏離路徑",
    "openpilot 사용 불가": "openpilot 無法使用", "시작 대기 중": "等待啟動中",
    "즉시 운전대를 잡으세요": "請立即接管方向盤", "시스템 응답 없음": "系統無回應",
    "기기를 재부팅하세요": "請重新啟動裝置", "확인 중": "檢查中",
    "저장소 없음": "無儲存庫", "브렌치 아님": "非分支狀態",
    "원격 설정 없음": "無遠端設定", "원격에서 삭제됨": "遠端已刪除",
    "원격 확인 실패": "遠端檢查失敗", "pull 확인 실패": "更新檢查失敗",
    "git pull 가능": "有可用更新", "구간단속": "區間測速", "커브": "彎道",
    "카메라": "測速照相", "방지턱": "減速丘", "어린이": "學區",
    "경찰": "警車", "도로제한": "道路速限", "모델": "模型",
    "가속": "加速", "에코": "節能", "감속": "減速",
    "매우나쁨": "非常差", "좋음": "良好", "보통": "普通", "나쁨": "差",
    "맑음": "晴朗", "구름조금": "多雲時晴", "안개": "起霧", "눈": "下雪",
    "비": "下雨", "뇌우": "雷雨", "흐림": "陰天", "오늘": "今日",
    "최고": "最高", "최저": "最低", "미세먼지": "細懸浮微粒",
    "시간": "小時", "분": "分鐘", "월": "月", "일": "日", "요일": "星期",
    "주차": "停車", "공기압 (psi)": "胎壓 (psi)", "이번 주행": "本次行程",
    "거리": "距離", "후진": "倒車", "가운데": "置中", "왼쪽": "向左",
    "오른쪽": "向右", "핸들": "方向盤", "후측방": "盲點偵測",
    "후방 카메라와 주변을 함께 확인하세요": "請同時確認倒車顯影與周圍環境",
    "신호 후보": "號誌候選", "이전 판독": "先前辨識", "시스템": "系統",
    "좌": "左", "우": "右",
    'EV6_PARK_WEEKDAYS_KO = ("월", "화", "수", "목", "금", "토", "일")': 'EV6_PARK_WEEKDAYS_KO = ("一", "二", "三", "四", "五", "六", "日")',
    '"신호 관찰: 일반 카메라에서 표시"': '"號誌觀察：僅於一般攝影機畫面顯示"',
    "'판독 중'": "'辨識中'", "'입력 대기'": "'等待輸入'",
    '"정지 예정"': '"即將停止"', '"조향"': '"轉向"',
    '"주변을 확인하세요"': '"請注意周圍環境"', '"합성 경고"': '"模擬警告"',
}

sorted_keys = sorted(replacements.keys(), key=len, reverse=True)
files = ["cluster_display.py", "cluster_git_status.py", "cluster_renderer.py", "render_gear_screens.py"]
all_cjk_chars = set("星期一二三四五六日天週年秒度公里公尺")

for fname in files:
    p = base / fname
    if not p.exists():
        continue
    text = p.read_text(encoding="utf-8")
    for k in sorted_keys:
        text = text.replace(k, replacements[k])
    text = text.replace("}星期\"", "}\"")
    text = text.replace("EV6_PARK_WEEKDAYS_KO[now.tm_wday]}星期", "EV6_PARK_WEEKDAYS_KO[now.tm_wday]}")
    p.write_text(text, encoding="utf-8")
    for ch in text:
        if 0x4E00 <= ord(ch) <= 0x9FFF:
            all_cjk_chars.add(ch)

cr = base / "cluster_renderer.py"
if cr.exists():
    cr_text = cr.read_text(encoding="utf-8")
    target_cand = "    def _font_candidates(self) -> list[Path]:\n        return ["
    replace_cand = '    def _font_candidates(self) -> list[Path]:\n        return [\n            Path("/usr/share/fonts/NotoSansTC-Regular.otf"),'
    if 'NotoSansTC-Regular.otf' not in cr_text:
        cr_text = cr_text.replace(target_cand, replace_cand, 1)

    cjk_codepoints_str = ", ".join(hex(ord(c)) for c in sorted(all_cjk_chars))
    target_cp = "*range(0xAC00, 0xD7A4),"
    replace_cp = f"*range(0xAC00, 0xD7A4),\n            {cjk_codepoints_str},"
    if "0x4e00" not in cr_text.lower() and cjk_codepoints_str not in cr_text:
        cr_text = cr_text.replace(target_cp, replace_cp, 1)
    cr.write_text(cr_text, encoding="utf-8")

print(f"✅ USB HUD 繁體中文化補丁套用完成（載入 {len(all_cjk_chars)} 字元）")

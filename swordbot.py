# -*- coding: utf-8 -*-
import sys
import io
import time
import re
import json


def ensure_utf8_streams():
    """일부 실행 환경에서는 stdout/stderr에 buffer가 없을 수 있어 안전하게 처리한다."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        buffer = getattr(stream, "buffer", None)
        if buffer is not None:
            setattr(sys, stream_name, io.TextIOWrapper(buffer, encoding="utf-8"))


ensure_utf8_streams()

missing_modules = []

try:
    import pyautogui
    pyautogui.FAILSAFE = True
except ModuleNotFoundError:
    pyautogui = None
    missing_modules.append("pyautogui")

try:
    import pyperclip
except ModuleNotFoundError:
    pyperclip = None
    missing_modules.append("pyperclip")

try:
    import keyboard
except ModuleNotFoundError:
    keyboard = None
    missing_modules.append("keyboard")

# ================= 기본 설정 =================
SLOW_START_LEVEL = 9    
FAST_DELAY = 2.7        
SLOW_DELAY = 4.5        
MIN_GOLD_LIMIT = 0      
USE_CUSTOM_POS = False  
CLIPBOARD_SAFETY_DELAY = 0.3

FIXED_X = None
FIXED_Y = None
FIXED_START_Y = None

CONFIG_FILE = "sword_config.json"
LOG_BUFFER_SIZE = 3000
MAX_LOG_FAIL = 10           

# ================= 상수 =================
MODE_TARGET = '1'
MODE_HIDDEN = '2'
MODE_MONEY  = '3'

CMD_ENHANCE = '/강화'
CMD_SELL    = '/판매'

# ================= 전역 변수 =================
paused = False        
force_restart = False 

class RestartException(Exception):
    pass

def print_status(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")


def check_dependencies():
    if not missing_modules:
        return True

    print_status("필수 모듈이 설치되지 않았습니다.")
    print_status(f"누락 모듈: {', '.join(missing_modules)}")
    print("\n아래 명령으로 설치 후 다시 실행하세요.")
    print("python3 -m pip install -r requirements.txt")
    return False

# ================= 설정 관리 =================
def load_config():
    global SLOW_START_LEVEL, FAST_DELAY, SLOW_DELAY, MIN_GOLD_LIMIT
    global USE_CUSTOM_POS, FIXED_X, FIXED_Y, FIXED_START_Y, CLIPBOARD_SAFETY_DELAY
    
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            SLOW_START_LEVEL = data.get('SLOW_START_LEVEL', 9)
            FAST_DELAY = data.get('FAST_DELAY', 2.5)
            SLOW_DELAY = data.get('SLOW_DELAY', 4.5)
            MIN_GOLD_LIMIT = data.get('MIN_GOLD_LIMIT', 0)
            USE_CUSTOM_POS = data.get('USE_CUSTOM_POS', False)
            FIXED_X = data.get('FIXED_X', None)
            FIXED_Y = data.get('FIXED_Y', None)
            FIXED_START_Y = data.get('FIXED_START_Y', None)
            CLIPBOARD_SAFETY_DELAY = data.get('CLIPBOARD_SAFETY_DELAY', 0.3)
            print_status("✅ 설정 파일 로드 완료")
    except FileNotFoundError:
        print_status("ℹ️ 설정 파일 없음, 기본값 사용")
    except Exception as e:
        print_status(f"⚠️ 설정 로드 오류: {e}")

def save_config():
    data = {
        'SLOW_START_LEVEL': SLOW_START_LEVEL,
        'FAST_DELAY': FAST_DELAY,
        'SLOW_DELAY': SLOW_DELAY,
        'MIN_GOLD_LIMIT': MIN_GOLD_LIMIT,
        'USE_CUSTOM_POS': USE_CUSTOM_POS,
        'FIXED_X': FIXED_X,
        'FIXED_Y': FIXED_Y,
        'FIXED_START_Y': FIXED_START_Y,
        'CLIPBOARD_SAFETY_DELAY': CLIPBOARD_SAFETY_DELAY
    }
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4)
        print_status("💾 설정 저장 완료")
    except Exception as e:
        print_status(f"⚠️ 설정 저장 실패: {e}")

# ================= 단축키 =================
def toggle_pause():
    global paused
    paused = not paused
    if paused:
        print("\n[II] 일시정지됨! (F8을 눌러 재개하세요)")
    else:
        print("\n[▶] 다시 시작합니다!")

def trigger_restart():
    global force_restart
    if not force_restart:
        print("\n\n[F9] 🔄 재시작 요청 감지! 메뉴로 이동합니다...")
        force_restart = True

try:
    if keyboard is not None:
        keyboard.add_hotkey('F8', toggle_pause)
        keyboard.add_hotkey('F9', trigger_restart)
except Exception as e:
    print_status(f"단축키 등록 실패: {e}")
    print_status("macOS에서는 접근성 권한 또는 관리자 권한이 필요할 수 있습니다.")

# ================= 핵심 함수 =================
def check_status():
    if force_restart:
        raise RestartException()
    while paused:
        time.sleep(0.1)
        if force_restart:
            raise RestartException()

def send_command(text, x, y):
    """명령어 입력 (안전장치 + 가변 딜레이 적용)"""
    check_status()
    
    # 1. 입력창 청소
    pyautogui.click(x, y)
    pyautogui.hotkey('ctrl', 'a')
    time.sleep(0.05)
    pyautogui.press('backspace')
    
    # 2. 클립보드 비우기
    pyperclip.copy("")

    for _ in range(5):
        check_status()
        pyperclip.copy(text)
        
        time.sleep(CLIPBOARD_SAFETY_DELAY)
        
        current_clip = pyperclip.paste().strip()
        
        if len(current_clip) > 20:
            pyperclip.copy("")
            continue
            
        if current_clip == text:
            time.sleep(0.05)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(0.1)
            pyautogui.press('enter')
            time.sleep(0.05)
            pyautogui.press('enter')
            return
            
    print_status("⚠️ 입력 실패 - 턴 스킵")

def get_chat_log(input_x, input_y, start_y):
    """로그 읽기"""
    check_status()
    pyperclip.copy("") 

    pyautogui.moveTo(input_x, start_y)
    pyautogui.mouseDown()
    time.sleep(0.1)
    pyautogui.moveTo(input_x, input_y, duration=0.4) 
    time.sleep(0.1)
    pyautogui.mouseUp()

    pyautogui.hotkey('ctrl', 'c')
    pyautogui.click(input_x, input_y)

    log = pyperclip.paste()
    pyperclip.copy("")
    
    return log[-LOG_BUFFER_SIZE:]

def check_gold_status(log):
    if MIN_GOLD_LIMIT <= 0:
        return True
    matches = re.findall(r'남은 골드:\s*([\d,]+)G', log)
    if matches:
        gold = int(matches[-1].replace(',', ''))
        if gold <= MIN_GOLD_LIMIT:
            print_status(f"⛔ 골드 제한 도달: {gold:,}G")
            return False
    return True

# ================= 메인 루프 =================
def main():
    global force_restart, paused, SLOW_START_LEVEL, FAST_DELAY, SLOW_DELAY
    global MIN_GOLD_LIMIT, CLIPBOARD_SAFETY_DELAY
    global USE_CUSTOM_POS, FIXED_X, FIXED_Y, FIXED_START_Y

    if not check_dependencies():
        return

    load_config()

    while True:
        force_restart = False
        paused = False
        restart_requested = False

        try:
            # -------- 메뉴 선택 --------
            mode = None
            while True:
                if USE_CUSTOM_POS:
                    pos_str = (
                        f"ON ({FIXED_X},{FIXED_Y})"
                        if FIXED_X is not None and FIXED_Y is not None
                        else "ON (마법사)"
                    )
                else:
                    pos_str = "OFF"

                print("\n" * 3)
                print("=== 카카오톡 검키우기 v10.2 ===")
                print(f"   [속도] {SLOW_START_LEVEL}강부터 감속 | 일반 {FAST_DELAY}초 | 고강 {SLOW_DELAY}초")
                print(f"   [자산] 최소 골드: {MIN_GOLD_LIMIT:,}G")
                print(f"   [좌표] 고정 모드: {pos_str}")
                print("---------------------------------------")
                print("1. 강화 목표 달성")
                print("2. 히든 검 뽑기")
                print("3. 단순 돈벌기")
                print("4. 옵션 설정")
                print("=======================================")

                try:
                    sel = input("선택 (1~4): ").strip()
                except EOFError:
                    return

                if sel == '4':
                    while True:
                        print("\n[옵션 설정]")
                        print(f"1. 감속 시작 레벨 ({SLOW_START_LEVEL}강)")
                        print(f"2. 일반 속도 ({FAST_DELAY}초)")
                        print(f"3. 고강 속도 ({SLOW_DELAY}초)")
                        print(f"4. 최소 골드 ({MIN_GOLD_LIMIT}G)")
                        print(f"5. 클립보드 안전 시간 ({CLIPBOARD_SAFETY_DELAY}초) ★렉 걸리면 올리세요")
                        print(f"6. 좌표 고정 ({'ON' if USE_CUSTOM_POS else 'OFF'})")
                        print("7. 좌표 직접 입력")
                        print("8. 뒤로 가기")

                        opt = input("변경할 번호: ").strip()
                        if opt == '1':
                            try:
                                SLOW_START_LEVEL = int(input("값: "))
                                save_config()
                            except Exception:
                                pass
                        elif opt == '2':
                            try:
                                FAST_DELAY = float(input("값: "))
                                save_config()
                            except Exception:
                                pass
                        elif opt == '3':
                            try:
                                SLOW_DELAY = float(input("값: "))
                                save_config()
                            except Exception:
                                pass
                        elif opt == '4':
                            try:
                                MIN_GOLD_LIMIT = int(input("값: "))
                                save_config()
                            except Exception:
                                pass
                        elif opt == '5':
                            print(">> 컴퓨터가 느리거나 채팅창 테러가 발생하면 0.5 이상으로 올리세요.")
                            try:
                                CLIPBOARD_SAFETY_DELAY = float(input("값(기본 0.3): "))
                                save_config()
                            except Exception:
                                pass
                        elif opt == '6':
                            USE_CUSTOM_POS = not USE_CUSTOM_POS
                            if not USE_CUSTOM_POS:
                                FIXED_X = None
                                FIXED_Y = None
                                FIXED_START_Y = None
                            save_config()
                        elif opt == '7':
                            try:
                                FIXED_X = int(input("X: "))
                                FIXED_Y = int(input("Y: "))
                                FIXED_START_Y = int(input("Start Y: "))
                                USE_CUSTOM_POS = True
                                save_config()
                            except Exception:
                                print("숫자만 입력하세요")
                        elif opt == '8' or opt == '':
                            break

                elif sel in [MODE_TARGET, MODE_HIDDEN, MODE_MONEY]:
                    mode = sel
                    break
                else:
                    print("잘못된 입력")

            if mode is None:
                return

            # -------- 게임 목표 설정 --------
            while True:
                try:
                    stop_num = int(input("\n몇 강까지?: "))
                    target_text = f"[+{stop_num}]"
                    break
                except Exception:
                    pass

            auto_sell = False
            if mode == MODE_HIDDEN:
                print("1. 목표 달성 시 멈춤")
                print("2. 판매 후 다시 뽑기(무한)")
                if input("선택: ") == '2':
                    auto_sell = True

            # -------- 좌표 설정 --------
            if USE_CUSTOM_POS:
                if FIXED_X is not None and FIXED_Y is not None and FIXED_START_Y is not None:
                    input_x, input_y, log_start_y = FIXED_X, FIXED_Y, FIXED_START_Y
                    print_status(f"저장된 좌표 사용: {input_x}, {input_y}")
                    time.sleep(1)
                else:
                    print("\n[좌표 설정 마법사]")
                    print("1. 입력창에 마우스 대세요 (3초)")
                    time.sleep(3)
                    input_x, input_y = pyautogui.position()
                    print("2. 로그 시작점(위쪽)에 마우스 대세요 (3초)")
                    time.sleep(3)
                    _, log_start_y = pyautogui.position()
                    FIXED_X, FIXED_Y, FIXED_START_Y = input_x, input_y, log_start_y
                    save_config()
            else:
                print("\n3초 뒤 시작 (입력창에 마우스)")
                time.sleep(3)
                input_x, input_y = pyautogui.position()
                log_start_y = input_y - 600

            print_status("🚀 매크로 시작 (F8:일시정지, F9:재시작)")

            # -------- 실행 루프 --------
            log_fail_count = 0
            current_delay = FAST_DELAY
            current_state = "FARMING" if mode == MODE_HIDDEN else "ENHANCING"

            while True:
                check_status()

                if current_state == "FARMING":
                    send_command(CMD_SELL, input_x, input_y)
                    time.sleep(FAST_DELAY)

                    log = get_chat_log(input_x, input_y, log_start_y)
                    if not log.strip():
                        log_fail_count += 1
                        if log_fail_count >= MAX_LOG_FAIL:
                            print_status("로그 인식 실패 누적")
                            break
                        continue
                    else:
                        log_fail_count = 0

                    if not check_gold_status(log):
                        break

                    if "새로운 검 획득:" in log:
                        last = log.split("새로운 검 획득:")[-1].strip()

                        is_trash = (
                            ('낡은 검' in last)
                            or ('낡은 몽둥이' in last)
                            or ('낡은 도끼' in last)
                            or ('낡은 망치' in last)
                        )

                        if is_trash:
                            send_command(CMD_ENHANCE, input_x, input_y)
                            time.sleep(FAST_DELAY)
                        else:
                            print_status(f"✨ 히든 아이템 발견! ({last[:20]}...)")
                            current_state = "ENHANCING"
                            current_delay = FAST_DELAY
                    else:
                        print_status("로그 판별 불가 (재시도)")

                elif current_state == "ENHANCING":
                    send_command(CMD_ENHANCE, input_x, input_y)
                    time.sleep(current_delay)

                    log = get_chat_log(input_x, input_y, log_start_y)
                    if not log.strip():
                        log_fail_count += 1
                        if log_fail_count >= MAX_LOG_FAIL:
                            print_status("로그 실패 누적 (중단)")
                            break
                        continue
                    else:
                        log_fail_count = 0

                    if "골드가 부족해" in log:
                        print_status("골드 부족 중단")
                        break
                    if not check_gold_status(log):
                        break

                    if mode == MODE_HIDDEN:
                        last_enhance_log = log.split("획득 검:")[-1] if "획득 검:" in log else log
                        if "낡은" in last_enhance_log:
                            print_status("검 파괴됨 -> 파밍 복귀")
                            send_command(CMD_ENHANCE, input_x, input_y)
                            time.sleep(FAST_DELAY)
                            current_state = "FARMING"
                            continue

                    if target_text in log:
                        print_status(f"목표 달성! {target_text}")
                        if mode == MODE_TARGET:
                            break
                        elif mode == MODE_HIDDEN:
                            if auto_sell:
                                current_state = "FARMING"
                                continue
                            else:
                                break
                        elif mode == MODE_MONEY:
                            send_command(CMD_SELL, input_x, input_y)
                            time.sleep(FAST_DELAY)
                            continue

                    m = re.findall(r'\[\+(\d+)\]', log)
                    if m:
                        lv = int(m[-1])
                        if lv >= stop_num:
                            print_status(f"🚀 목표 도달 확인! (현재: +{lv})")
                            if mode == MODE_TARGET:
                                break
                            elif mode == MODE_HIDDEN:
                                if auto_sell:
                                    current_state = "FARMING"
                                    continue
                                else:
                                    break
                            elif mode == MODE_MONEY:
                                send_command(CMD_SELL, input_x, input_y)
                                time.sleep(FAST_DELAY)
                                continue

                        current_delay = SLOW_DELAY if lv >= SLOW_START_LEVEL else FAST_DELAY

        except RestartException:
            print_status("재시작 처리 중...")
            restart_requested = True
        except KeyboardInterrupt:
            print("\n사용자 종료")
            return
        except Exception as e:
            print(f"\n에러 발생: {e}")
            return

        if restart_requested:
            continue

        if input("R 입력 시 재시작: ").lower() != 'r':
            return


if __name__ == "__main__":
    main()

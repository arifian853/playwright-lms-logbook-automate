import os
import time
import sys
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright
from dotenv import load_dotenv

# Memastikan output konsol menggunakan encoding UTF-8 untuk menghindari error karakter unicode di Windows
if sys.platform.startswith('win'):
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Load environment variables dari .env
load_dotenv(override=True)

# Kredensial & URL
USERNAME = os.getenv("USERNAME")
PASSWORD = os.getenv("PASSWORD")
LOGIN_URL = "https://lms.infinitelearningstudent.id/login/?lang=en"

# Daftar ID Kuis (Bulan) yang akan dinilai secara berurutan
QUIZ_IDS = ["3684", "3685", "3686", "3687"]
    
# Komentar default untuk logbook
COMMENT_TEXT = "Sangat Baik"

def login_with_retry(page, max_retries=5):
    """
    Mencoba login ke LMS. Jika gagal, sistem akan otomatis mengulang 
    menggunakan kredensial yang sama hingga batas max_retries.
    """
    for attempt in range(1, max_retries + 1):
        try:
            print(f"[{attempt}/{max_retries}] Mencoba login...")
            page.goto(LOGIN_URL)
            page.wait_for_selector("input[name='username']", timeout=10000)
            
            # Input data login
            page.fill("input[name='username']", USERNAME)
            page.fill("input[name='password']", PASSWORD)
            
            # Klik tombol login
            page.click("button:has-text('Log in'), #loginbtn, input[type='submit']")
            
            # Deteksi apakah berhasil diarahkan ke dashboard
            page.wait_for_url("**/my/**", timeout=15000)
            print("Login Berhasil!")
            return True
        except Exception as e:
            print(f"Login gagal pada percobaan ke-{attempt}. Mengulang... (Error: {e})")
            time.sleep(2)
    return False

def grade_all_questions():
    with sync_playwright() as p:
        # headless=False agar Anda bisa melihat browser bekerja secara visual
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        # Eksekusi fungsi login dengan sistem retry
        if not login_with_retry(page):
            print("Gagal masuk ke sistem setelah batas percobaan habis.")
            browser.close()
            return

        for quiz_id in QUIZ_IDS:
            # Navigasi ke halaman report quiz overview
            report_url = f"https://lms.infinitelearningstudent.id/mod/quiz/report.php?id={quiz_id}&mode=overview"
            print(f"\nMembuka halaman report overview (QUIZ ID: {quiz_id}): {report_url}")
            page.goto(report_url)
            page.wait_for_load_state("load")

            # Set page size ke 100 agar semua data termuat dalam satu halaman (menghindari paginasi)
            try:
                pagesize_selector = "input#id_pagesize"
                submit_filter_selector = "input#id_submitbutton"
                page.wait_for_selector(pagesize_selector, timeout=5000)
                print("Mengubah ukuran halaman menjadi 100 untuk memuat semua baris...")
                page.fill(pagesize_selector, "100")
                page.click(submit_filter_selector)
                page.wait_for_load_state("load")
            except Exception as e:
                print(f"Catatan: Gagal mengubah page size (mungkin element tidak ada): {e}")

            # Mengumpulkan semua link pertanyaan yang membutuhkan nilai (Requires grading)
            print(f"Mencari pengerjaan murid yang perlu dinilai untuk QUIZ ID {quiz_id}...")
            
            try:
                # Cari apakah ada element yang menandakan perlu dinilai
                page.wait_for_selector("a:has(span.requiresgrading)", timeout=5000)
                has_grading = True
            except Exception:
                has_grading = False

            if not has_grading:
                print(f"Tidak ada pekerjaan murid yang perlu dinilai untuk QUIZ ID {quiz_id}.")
                continue

            requires_grading_links = page.locator("a:has(span.requiresgrading)").all()
            
            grading_tasks = []
            for link in requires_grading_links:
                href = link.get_attribute("href")
                if href and "reviewquestion.php" in href:
                    parsed = urlparse(href)
                    params = parse_qs(parsed.query)
                    attempt_id = params.get("attempt", [None])[0]
                    slot_id = params.get("slot", [None])[0]
                    if attempt_id and slot_id:
                        grading_tasks.append((attempt_id, slot_id))

            # Hapus duplikasi tugas grading jika ada
            grading_tasks = list(set(grading_tasks))
            # Urutkan tugas agar berjalan teratur
            grading_tasks.sort(key=lambda x: (int(x[0]), int(x[1])))
            total_tasks = len(grading_tasks)

            if total_tasks == 0:
                print(f"Tidak ada pekerjaan murid yang perlu dinilai untuk QUIZ ID {quiz_id}.")
                continue

            print(f"Menemukan {total_tasks} slot pertanyaan yang perlu dinilai.")

            # Melakukan grading satu per satu
            for idx, (attempt_id, slot_id) in enumerate(grading_tasks, 1):
                comment_url = f"https://lms.infinitelearningstudent.id/mod/quiz/comment.php?attempt={attempt_id}&slot={slot_id}"
                print(f"  [{idx}/{total_tasks}] Menilai Attempt: {attempt_id}, Slot: {slot_id}")
                
                try:
                    page.goto(comment_url)
                    # Tunggu field nilai muncul (tidak perlu menunggu seluruh halaman selesai loading penuh)
                    mark_selector = "input[id$='-mark']"
                    page.wait_for_selector(mark_selector, timeout=10000)

                    # Isi nilai 1
                    page.fill(mark_selector, "1")

                    # Isi komentar via TinyMCE API jika editor aktif
                    try:
                        textarea_id = page.evaluate("() => { const ta = document.querySelector('textarea[id$=-comment_id]'); return ta ? ta.id : null; }")
                        if textarea_id:
                            page.evaluate(f"tinymce.get('{textarea_id}').setContent('{COMMENT_TEXT}')")
                    except Exception as comment_err:
                        print(f"    Gagal menulis komentar (nilai tetap diisi): {comment_err}")

                    # Simpan
                    save_button_selector = "input#id_submitbutton, input[type='submit'][value='Save']"
                    page.click(save_button_selector)
                    
                    # Tunggu sampai halaman selesai memproses
                    try:
                        page.wait_for_load_state("load", timeout=5000)
                    except Exception:
                        pass
                    
                    # Verifikasi sukses berdasarkan teks di halaman
                    body_text = page.locator("body").inner_text()
                    if "saved" in body_text.lower() or "simpan" in body_text.lower():
                        print(f"    Sukses menilai Attempt {attempt_id} Slot {slot_id}!")
                    else:
                        print(f"    Peringatan: Teks konfirmasi tidak ditemukan, tetapi form telah disubmit.")
                    
                    # Jeda minimal agar tidak overload dan tetap cepat
                    time.sleep(0.2)

                except Exception as task_err:
                    print(f"    Gagal memproses Attempt {attempt_id} Slot {slot_id}: {task_err}")

        print("\nSemua proses grading selesai!")
        browser.close()

if __name__ == "__main__":
    grade_all_questions()
import os
import time
import sys
import webbrowser
from datetime import datetime
from urllib.parse import urlparse, parse_qs
# pyrefly: ignore [missing-import]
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

# Mapping Quiz ID ke nama bulan
QUIZ_MONTH_MAP = {
    "3684": "Bulan 1",
    "3685": "Bulan 2",
    "3686": "Bulan 3",
    "3687": "Bulan 4",
}

# Komentar default untuk logbook
COMMENT_TEXT = "Sangat Baik"

# Path untuk file report HTML
REPORT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "report.html")


def login_with_retry(page, max_retries=5):
    """
    Mencoba login ke LMS. Jika gagal, sistem akan otomatis mengulang 
    menggunakan kredensial yang sama hingga batas max_retries.
    """
    for attempt in range(1, max_retries + 1):
        try:
            print(f"[{attempt}/{max_retries}] Mencoba login...")
            page.goto(LOGIN_URL, timeout=30000)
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
            print(f"Login gagal pada percobaan ke-{attempt}. Mengulang... (Error: {type(e).__name__})")
            time.sleep(2)
    return False


def scrape_student_table(page, quiz_id):
    """
    Mengambil data siswa dari tabel overview quiz.
    Mengembalikan list of dict: [{"name": ..., "status": ..., "grade": ...}, ...]
    """
    students = []
    try:
        # Tunggu tabel muncul
        table_selector = "table#attempts"
        page.wait_for_selector(table_selector, timeout=10000)

        # Ambil semua baris data (bukan header)
        rows = page.locator(f"{table_selector} tbody tr").all()

        for row in rows:
            try:
                cells = row.locator("td").all()
                if len(cells) < 3:
                    continue

                # Ambil data dari kolom — struktur tabel Moodle quiz overview:
                # Kolom biasanya: checkbox | foto | nama lengkap | ... | state | grade ...
                # Kita cari berdasarkan konten kolom

                # Nama: cari link di baris yang mengarah ke profile user
                name = ""
                try:
                    name_link = row.locator("a[href*='user/view.php'], a[href*='user/profile.php']").first
                    if name_link.count() > 0:
                        # Coba ambil dari title attribute (kadang berisi nama lengkap)
                        try:
                            title = name_link.get_attribute("title")
                            if title and len(title) > 2:
                                name = title.strip()
                        except Exception:
                            pass

                        # Fallback ke inner text (bisa berupa inisial jika privacy Moodle aktif)
                        if not name:
                            name = name_link.inner_text().strip()
                except Exception:
                    pass

                # Jika nama kosong, coba ambil dari kolom fullname
                if not name:
                    try:
                        fullname_cell = row.locator("td.cell.c2, td.cell.c3")
                        if fullname_cell.count() > 0:
                            name = fullname_cell.first.inner_text().strip()
                    except Exception:
                        pass

                if not name:
                    continue

                # Filter baris summary/aggregate dari Moodle (bukan siswa)
                name_lower = name.lower()
                if any(skip in name_lower for skip in ["overall average", "total", "rata-rata"]):
                    continue

                # Status: cari kolom yang berisi status attempt
                status = "-"
                try:
                    state_cell = row.locator("td:has-text('Finished'), td:has-text('In progress'), td:has-text('Not attempted'), td:has-text('Never submitted')")
                    if state_cell.count() > 0:
                        status = state_cell.first.inner_text().strip()
                except Exception:
                    pass

                # Grade: cari kolom yang berisi nilai numerik
                grade = "-"
                try:
                    # Cari cell yang mengandung link reviewattempt (biasanya kolom grade)
                    grade_cell = row.locator("td a[href*='review.php']")
                    if grade_cell.count() > 0:
                        grade = grade_cell.first.inner_text().strip()
                    else:
                        # Fallback: cari cell dengan angka/pola nilai
                        all_cells = row.locator("td").all()
                        for cell in all_cells:
                            text = cell.inner_text().strip()
                            # Pola nilai: "1.00", "0.50", dll
                            if text and any(c.isdigit() for c in text) and ('.' in text or '/' in text):
                                # Pastikan bukan tanggal atau ID
                                if len(text) <= 20 and not text.startswith('20'):
                                    grade = text
                                    break
                except Exception:
                    pass

                students.append({
                    "name": name,
                    "status": status,
                    "grade": grade,
                })
            except Exception:
                # Skip baris yang bermasalah, lanjut ke baris berikutnya
                continue

    except Exception as e:
        print(f"  Peringatan: Gagal membaca tabel siswa untuk QUIZ ID {quiz_id} ({type(e).__name__})")

    return students


def classify_students(students):
    """
    Mengklasifikasikan siswa menjadi 'sudah mengerjakan' dan 'belum mengerjakan'.
    
    Sudah mengerjakan: status mengandung 'Finished'
    Belum mengerjakan: status 'Not attempted', 'In progress', 'Never submitted', atau '-'
    """
    sudah = []
    belum = []

    for s in students:
        status_lower = s["status"].lower()
        if "finished" in status_lower:
            sudah.append(s)
        else:
            belum.append(s)

    return sudah, belum


def generate_html_report(report_data):
    """
    Menghasilkan file report HTML dengan desain sederhana dan bersih.
    report_data: dict { quiz_id: { "month_name": str, "students": list, "graded_count": int } }
    """
    timestamp = datetime.now().strftime("%d %B %Y, %H:%M:%S")

    # Build per-month sections
    months_html = ""
    summary_rows = ""

    for quiz_id in QUIZ_IDS:
        data = report_data.get(quiz_id)
        if not data:
            continue

        month_name = data["month_name"]
        students = data.get("students", [])
        graded_count = data.get("graded_count", 0)

        sudah, belum = classify_students(students)

        # Summary row
        total = len(students)
        summary_rows += f"""
        <tr>
            <td>{month_name}</td>
            <td style="color:#888;font-family:monospace">{quiz_id}</td>
            <td>{total}</td>
            <td style="color:#16a34a;font-weight:600">{len(sudah)}</td>
            <td style="color:#dc2626;font-weight:600">{len(belum)}</td>
            <td style="color:#2563eb;font-weight:600">{graded_count}</td>
        </tr>"""

        # Detail tables — Belum Mengerjakan
        belum_rows = ""
        if belum:
            for i, s in enumerate(belum, 1):
                status_color = "#d97706" if "in progress" in s["status"].lower() else "#dc2626"
                belum_rows += f"""
                <tr>
                    <td>{i}</td>
                    <td>{s['name']}</td>
                    <td style="color:{status_color}">{s['status']}</td>
                    <td>{s['grade']}</td>
                </tr>"""
        else:
            belum_rows = '<tr><td colspan="4" style="text-align:center;color:#888;padding:1.5rem;font-style:italic">Semua siswa sudah mengerjakan! &#127881;</td></tr>'

        # Detail tables — Sudah Mengerjakan
        sudah_rows = ""
        if sudah:
            for i, s in enumerate(sudah, 1):
                sudah_rows += f"""
                <tr>
                    <td>{i}</td>
                    <td>{s['name']}</td>
                    <td style="color:#16a34a">{s['status']}</td>
                    <td>{s['grade']}</td>
                </tr>"""
        else:
            sudah_rows = '<tr><td colspan="4" style="text-align:center;color:#888;padding:1.5rem;font-style:italic">Belum ada siswa yang mengerjakan</td></tr>'

        months_html += f"""
        <div class="section" id="month-{quiz_id}">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:1rem;padding-bottom:0.5rem;border-bottom:2px solid #e5e7eb">
                <h2 style="font-size:1.25rem;font-weight:700;color:#1f2937">{month_name}</h2>
                <div style="display:flex;gap:0.5rem">
                    <span style="padding:0.25rem 0.75rem;border-radius:999px;font-size:0.8rem;font-weight:600;background:#dcfce7;color:#16a34a">{len(sudah)} Selesai</span>
                    <span style="padding:0.25rem 0.75rem;border-radius:999px;font-size:0.8rem;font-weight:600;background:#fef2f2;color:#dc2626">{len(belum)} Belum</span>
                </div>
            </div>

            <div style="display:grid;grid-template-columns:1fr 1fr;gap:1.5rem">
                <div>
                    <h3 style="font-size:0.95rem;font-weight:600;color:#dc2626;margin-bottom:0.75rem">&#10060; Belum Mengerjakan ({len(belum)})</h3>
                    <table>
                        <thead><tr><th>No</th><th>Nama Siswa</th><th>Status</th><th>Nilai</th></tr></thead>
                        <tbody>{belum_rows}</tbody>
                    </table>
                </div>
                <div>
                    <h3 style="font-size:0.95rem;font-weight:600;color:#16a34a;margin-bottom:0.75rem">&#9989; Sudah Mengerjakan ({len(sudah)})</h3>
                    <table>
                        <thead><tr><th>No</th><th>Nama Siswa</th><th>Status</th><th>Nilai</th></tr></thead>
                        <tbody>{sudah_rows}</tbody>
                    </table>
                </div>
            </div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Laporan Logbook Mentee — LMS Infinite Learning</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: 'Inter', sans-serif; background: #f9fafb; color: #1f2937; padding: 2rem; line-height: 1.5; }}
        .container {{ max-width: 1100px; margin: 0 auto; }}
        h1 {{ font-size: 1.5rem; font-weight: 700; color: #111827; margin-bottom: 0.25rem; }}
        .subtitle {{ color: #6b7280; font-size: 0.9rem; }}
        .timestamp {{ display: inline-block; margin-top: 0.5rem; padding: 0.25rem 0.75rem; background: #eef2ff; color: #4f46e5; border-radius: 999px; font-size: 0.75rem; font-weight: 500; }}
        .header {{ margin-bottom: 2rem; padding-bottom: 1.5rem; border-bottom: 1px solid #e5e7eb; }}
        table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
        th {{ text-align: left; padding: 0.6rem 0.75rem; font-size: 0.7rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; color: #6b7280; background: #f3f4f6; border-bottom: 1px solid #e5e7eb; }}
        td {{ padding: 0.5rem 0.75rem; border-bottom: 1px solid #f3f4f6; }}
        tr:hover {{ background: #f9fafb; }}
        .summary {{ background: white; border: 1px solid #e5e7eb; border-radius: 8px; padding: 1.25rem; margin-bottom: 2rem; }}
        .summary h2 {{ font-size: 1rem; font-weight: 600; color: #374151; margin-bottom: 0.75rem; }}
        .section {{ background: white; border: 1px solid #e5e7eb; border-radius: 8px; padding: 1.25rem; margin-bottom: 1.5rem; }}
        .nav {{ display: flex; gap: 0.5rem; margin-bottom: 1.5rem; flex-wrap: wrap; }}
        .nav a {{ padding: 0.35rem 0.9rem; border-radius: 999px; background: white; border: 1px solid #d1d5db; color: #374151; text-decoration: none; font-size: 0.8rem; font-weight: 500; }}
        .nav a:hover {{ background: #eef2ff; border-color: #818cf8; color: #4f46e5; }}
        .footer {{ text-align: center; margin-top: 2rem; padding: 1rem; color: #9ca3af; font-size: 0.75rem; }}
        @media (max-width: 900px) {{ .section div[style*="grid"] {{ grid-template-columns: 1fr !important; }} }}
        @media print {{ body {{ background: white; padding: 0.5rem; }} .nav {{ display: none; }} .summary, .section {{ border: 1px solid #ccc; box-shadow: none; }} }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>Laporan Status Logbook Mentee</h1>
            <p class="subtitle">LMS Infinite Learning — Otomasi Penilaian Logbook</p>
            <span class="timestamp">Digenerate: {timestamp}</span>
        </div>

        <div class="nav">
            {"".join(f'<a href="#month-{qid}">{QUIZ_MONTH_MAP.get(qid, f"Quiz {qid}")}</a>' for qid in QUIZ_IDS if qid in report_data)}
        </div>

        <div class="summary">
            <h2>Ringkasan</h2>
            <table>
                <thead>
                    <tr>
                        <th>Bulan</th>
                        <th>Quiz ID</th>
                        <th>Total Siswa</th>
                        <th>Sudah Selesai</th>
                        <th>Belum Selesai</th>
                        <th>Dinilai Hari Ini</th>
                    </tr>
                </thead>
                <tbody>
                    {summary_rows}
                </tbody>
            </table>
        </div>

        {months_html}

        <div class="footer">
            <p>Digenerate otomatis oleh Playwright LMS Logbook Automate &mdash; {timestamp}</p>
        </div>
    </div>
</body>
</html>"""

    try:
        with open(REPORT_PATH, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"\nReport HTML berhasil digenerate: {REPORT_PATH}")
        return True
    except Exception as e:
        print(f"\nGagal menyimpan report HTML: {type(e).__name__} - {e}")
        return False


def grade_all_questions():
    """
    Fungsi utama: login, scrape data siswa, grading, dan generate report HTML.
    """
    # Data untuk report — dikumpulkan selama proses
    report_data = {}
    browser = None

    try:
        with sync_playwright() as p:
            try:
                # headless=False agar Anda bisa melihat browser bekerja secara visual
                browser = p.chromium.launch(headless=False)
            except Exception as e:
                print(f"Gagal membuka browser: {type(e).__name__} - {e}")
                print("Pastikan Chromium sudah diinstall: playwright install chromium")
                return

            try:
                context = browser.new_context()
                page = context.new_page()
            except Exception as e:
                print(f"Gagal membuat halaman browser: {type(e).__name__}")
                browser.close()
                return

            # Eksekusi fungsi login dengan sistem retry
            if not login_with_retry(page):
                print("Gagal masuk ke sistem setelah batas percobaan habis.")
                browser.close()
                return

            for quiz_id in QUIZ_IDS:
                month_name = QUIZ_MONTH_MAP.get(quiz_id, f"Quiz {quiz_id}")

                # Inisialisasi data report untuk quiz ini
                report_data[quiz_id] = {
                    "month_name": month_name,
                    "students": [],
                    "graded_count": 0,
                }

                # Navigasi ke halaman report quiz overview
                report_url = f"https://lms.infinitelearningstudent.id/mod/quiz/report.php?id={quiz_id}&mode=overview"
                print(f"\nMembuka halaman report overview ({month_name}, QUIZ ID: {quiz_id}): {report_url}")

                try:
                    page.goto(report_url, timeout=30000)
                    page.wait_for_load_state("load", timeout=15000)
                except Exception as e:
                    print(f"  Gagal membuka halaman report untuk QUIZ ID {quiz_id}: {type(e).__name__}")
                    print(f"  Melewati quiz ini dan melanjutkan ke quiz berikutnya...")
                    continue

                # Set page size ke 100 agar semua data termuat dalam satu halaman (menghindari paginasi)
                try:
                    pagesize_selector = "input#id_pagesize"
                    submit_filter_selector = "input#id_submitbutton"
                    page.wait_for_selector(pagesize_selector, timeout=5000)
                    print("Mengubah ukuran halaman menjadi 100 untuk memuat semua baris...")
                    page.fill(pagesize_selector, "100")
                    page.click(submit_filter_selector)
                    page.wait_for_load_state("load", timeout=10000)
                except Exception:
                    # Tidak fatal — mungkin elemen tidak ada atau page size sudah cukup
                    pass

                # Scrape data siswa dari tabel overview
                print(f"Mengambil data siswa dari tabel overview...")
                students = scrape_student_table(page, quiz_id)
                report_data[quiz_id]["students"] = students
                print(f"  Ditemukan {len(students)} siswa dalam tabel.")

                # Mengumpulkan semua link pertanyaan yang membutuhkan nilai (Requires grading)
                print(f"Mencari pengerjaan murid yang perlu dinilai untuk QUIZ ID {quiz_id}...")
                
                has_grading = False
                try:
                    # Cari apakah ada element yang menandakan perlu dinilai
                    page.wait_for_selector("a:has(span.requiresgrading)", timeout=5000)
                    has_grading = True
                except Exception:
                    has_grading = False

                if not has_grading:
                    print(f"Tidak ada pekerjaan murid yang perlu dinilai untuk QUIZ ID {quiz_id}.")
                    continue

                requires_grading_links = []
                try:
                    requires_grading_links = page.locator("a:has(span.requiresgrading)").all()
                except Exception:
                    print(f"  Gagal mengambil daftar grading links untuk QUIZ ID {quiz_id}.")
                    continue

                grading_tasks = []
                for link in requires_grading_links:
                    try:
                        href = link.get_attribute("href")
                        if href and "reviewquestion.php" in href:
                            parsed = urlparse(href)
                            params = parse_qs(parsed.query)
                            attempt_id = params.get("attempt", [None])[0]
                            slot_id = params.get("slot", [None])[0]
                            if attempt_id and slot_id:
                                grading_tasks.append((attempt_id, slot_id))
                    except Exception:
                        continue

                # Hapus duplikasi tugas grading jika ada
                grading_tasks = list(set(grading_tasks))
                # Urutkan tugas agar berjalan teratur
                try:
                    grading_tasks.sort(key=lambda x: (int(x[0]), int(x[1])))
                except (ValueError, TypeError):
                    pass

                total_tasks = len(grading_tasks)

                if total_tasks == 0:
                    print(f"Tidak ada pekerjaan murid yang perlu dinilai untuk QUIZ ID {quiz_id}.")
                    continue

                print(f"Menemukan {total_tasks} slot pertanyaan yang perlu dinilai.")
                graded_in_quiz = 0

                # Melakukan grading satu per satu
                for idx, (attempt_id, slot_id) in enumerate(grading_tasks, 1):
                    comment_url = f"https://lms.infinitelearningstudent.id/mod/quiz/comment.php?attempt={attempt_id}&slot={slot_id}"
                    print(f"  [{idx}/{total_tasks}] Menilai Attempt: {attempt_id}, Slot: {slot_id}")
                    
                    try:
                        page.goto(comment_url, timeout=20000)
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
                        except Exception:
                            # Komentar gagal bukan masalah fatal — nilai tetap terisi
                            pass

                        # Simpan
                        save_button_selector = "input#id_submitbutton, input[type='submit'][value='Save']"
                        page.click(save_button_selector)
                        
                        # Tunggu sampai halaman selesai memproses
                        try:
                            page.wait_for_load_state("load", timeout=5000)
                        except Exception:
                            pass
                        
                        print(f"    Sukses menilai Attempt {attempt_id} Slot {slot_id}!")
                        graded_in_quiz += 1
                        
                        # Jeda minimal agar tidak overload dan tetap cepat
                        time.sleep(0.2)

                    except Exception as task_err:
                        print(f"    Gagal memproses Attempt {attempt_id} Slot {slot_id}: {type(task_err).__name__}")

                report_data[quiz_id]["graded_count"] = graded_in_quiz

            # Generate report HTML
            print("\n" + "=" * 60)
            print("Menggenerate laporan HTML...")
            if generate_html_report(report_data):
                try:
                    webbrowser.open(f"file:///{REPORT_PATH.replace(os.sep, '/')}")
                    print("Report dibuka di browser!")
                except Exception:
                    print(f"Report tersimpan di: {REPORT_PATH}")
                    print("Silakan buka file tersebut di browser Anda.")
            print("=" * 60)

            print("\nSemua proses grading selesai!")

            # Tutup browser dengan aman
            try:
                browser.close()
                browser = None
            except Exception:
                pass

    except KeyboardInterrupt:
        print("\n\nProses dibatalkan oleh pengguna.")
    except Exception as e:
        print(f"\nTerjadi kesalahan fatal: {type(e).__name__} - {e}")
    finally:
        # Pastikan browser selalu ditutup
        if browser:
            try:
                browser.close()
            except Exception:
                pass

        # Generate report meskipun terjadi error (jika ada data)
        if report_data and not os.path.exists(REPORT_PATH):
            try:
                print("\nMencoba generate report dari data yang sudah terkumpul...")
                generate_html_report(report_data)
            except Exception:
                pass


if __name__ == "__main__":
    grade_all_questions()
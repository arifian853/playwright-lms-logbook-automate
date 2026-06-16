# Panduan Otomasi Penilaian Logbook Mentee (Moodle LMS)

Repositori ini berisi skrip otomatisasi menggunakan Python dan Playwright untuk membantu Mentor menilai logbook kuis para mentee di LMS Infinite Learning secara otomatis. Skrip ini akan menyaring semua kuis yang membutuhkan penilaian, lalu memberikan nilai **1.00** dan mengisi komentar **"Sangat Baik"** secara berurutan.

---

## 📋 Persyaratan Sistem

Pastikan komputer Anda sudah terinstall:
1. **Python** (versi 3.8 atau lebih baru).
2. **uv** (opsional, sangat direkomendasikan untuk instalasi cepat) atau **pip**.

---

## ⚡ Cara Instalasi `uv`

`uv` adalah package manager Python modern yang dibuat oleh Astral. `uv` sangat direkomendasikan karena kinerjanya 10-100x lebih cepat daripada `pip` standar.

**Untuk Windows (PowerShell):**
Jalankan perintah berikut di PowerShell Anda:
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**Untuk macOS/Linux:**
Jalankan perintah berikut di terminal:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Metode Alternatif (Via `pip`):**
Jika perintah di atas mengalami masalah, Anda juga bisa menginstall `uv` melalui pip bawaan Python:
```bash
pip install uv
```

---

## ⚙️ Instalasi & Persiapan Virtual Environment (venv)

Menggunakan Virtual Environment sangat disarankan agar library yang digunakan dalam otomasi ini tidak bentrok dengan program Python lain di komputer Anda.

### Langkah 1: Salin Proyek
Salin seluruh file dalam folder ini ke komputer Anda, lalu buka terminal (Command Prompt atau PowerShell) di dalam folder tersebut.

### Langkah 2: Buat & Aktifkan Virtual Environment

Pilih salah satu metode di bawah ini (menggunakan **`uv`** atau **Python bawaan**):

#### Pilihan A: Menggunakan `uv` (Rekomendasi - Sangat Cepat)
1. **Buat Virtual Environment:**
   ```powershell
   uv venv
   ```
2. **Aktifkan Virtual Environment:**
   - **Windows (PowerShell):**
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   - **Windows (Command Prompt):**
     ```cmd
     .venv\Scripts\activate.bat
     ```
   - **macOS/Linux:**
     ```bash
     source .venv/bin/activate
     ```
3. **Install Dependencies:**
   ```powershell
   uv pip install -r requirements.txt
   ```
4. **Install Browser Playwright (Chromium):**
   ```powershell
   uv run playwright install chromium
   ```

#### Pilihan B: Menggunakan Python Standar (Tanpa `uv`)
1. **Buat Virtual Environment:**
   ```powershell
   python -m venv .venv
   ```
2. **Aktifkan Virtual Environment:**
   - **Windows (PowerShell):**
     ```powershell
     .venv\Scripts\Activate.ps1
     ```
   - **Windows (Command Prompt):**
     ```cmd
     .venv\Scripts\activate.bat
     ```
   - **macOS/Linux:**
     ```bash
     source .venv/bin/activate
     ```
3. **Install Dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
4. **Install Browser Playwright (Chromium):**
   ```powershell
   playwright install chromium
   ```

---

## 🔧 Konfigurasi Mentor (.env & app.py)

Sebelum menjalankan skrip, Anda perlu mengonfigurasi kredensial login dan target kuis.

### 1. Konfigurasi Kredensial (`.env`)
Salin file `.env-example` menjadi `.env` di direktori utama proyek Anda, lalu buka file tersebut dan isi dengan kredensial LMS Anda:
```env
USERNAME=username_lms_anda
PASSWORD=password_lms_anda
```

### 2. Konfigurasi Target Kuis & Komentar (`app.py`)
Buka file [app.py](file:///d:/Projects/automate_logbook/app.py) menggunakan editor teks pilihan Anda (Notepad, VS Code, dll) dan ubah nilai variabel berikut jika diperlukan:

```python
# Daftar ID Kuis (Bulan) yang akan dinilai secara berurutan
QUIZ_IDS = ["3684", "3685", "3686", "3687"]

# Komentar default yang akan ditulis di logbook
COMMENT_TEXT = "Sangat Baik"
```

### 🔍 Cara Menemukan `QUIZ_ID` untuk Bulan Tertentu

Setiap kuis/bulan memiliki ID unik di LMS. Untuk mengetahuinya:
1. Masuk (Login) ke LMS Infinite Learning secara manual melalui browser Anda.
2. Pergi ke halaman kuis bulan yang ingin dinilai (misalnya **Bulan ke-2**).
3. Lihat bagian **alamat URL** pada browser Anda.
4. Anda akan melihat tautan seperti berikut:
   `https://lms.infinitelearningstudent.id/mod/quiz/view.php?id=3686`
5. Ambil angka di paling ujung setelah `id=` (pada contoh di atas adalah **`3686`**).
6. Masukkan angka tersebut ke dalam daftar `QUIZ_IDS` di file `app.py`. Skrip akan memeriksa setiap ID secara berurutan dan melewatinya secara otomatis tanpa error apabila tidak ada pekerjaan yang perlu dinilai.

---

## 🚀 Cara Menjalankan

Pastikan virtual environment Anda **masih dalam keadaan aktif** (ditandai dengan adanya teks `(.venv)` di awal baris terminal Anda). Jalankan perintah berikut:

**Jika menggunakan `uv`:**
```powershell
uv run app.py
```

**Jika menggunakan Python Standar:**
```powershell
python app.py
```

### 🖥️ Apa yang Akan Terjadi?
1. Jendela browser otomatis (Chromium) akan terbuka secara visual (`headless=False`).
2. Skrip login ke LMS menggunakan akun Anda.
3. Skrip menuju ke halaman kuis overview, mendeteksi seluruh mentee berstatus **"Requires grading"** (Belum dinilai), dan mengurutkannya secara teratur.
4. Skrip membuka panel nilai per pertanyaan, mengisi nilai **1**, menulis **"Sangat Baik"** di komentar via TinyMCE API, lalu menyimpan.
5. Skrip akan menyelesaikan kuis Pertanyaan 1 s.d 4 secara berurutan untuk mentee tersebut sebelum berlanjut ke mentee berikutnya.
6. Terminal Anda menampilkan progres log secara real-time.

---

## ⚠️ Catatan Penting

- **Mode Headless**: Jika ingin proses berjalan di latar belakang tanpa membuka jendela browser visual, ubah baris `headless=False` menjadi `headless=True` pada bagian fungsi `grade_all_questions()` di `app.py`.
- **Keamanan Akun**: Jangan membagikan file `.env` yang berisi username/password Anda ke publik (misalnya GitHub publik). File `.env` sudah masuk ke daftar `.gitignore` agar tidak terunggah ke repositori secara tidak sengaja.

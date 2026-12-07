# PPW: Analisis Bibliometrik Berbasis Graf

Tugas UAS Pencarian & Penambangan Web. Program ini melakukan crawling paper dari [OpenAlex](https://openalex.org)
dan **Scopus**, lalu daftar referensinya dengan **kedalaman 1**, lalu membangun graf sitasi, ko-sitasi, dan kopling
bibliografis, serta menghitung PageRank (link analysis). Semua hasil ditampilkan di website beserta penjelasannya.

Topik kueri diambil dari skripsi: *Klasifikasi Multi-Kelas Video YouTube Bidang Informatika Berdasarkan Metadata Teks*.

## Kata kunci (backend)

Kueri disimpan di **`api/_kueri.py`** (diambil dari `kueri.py` paket SLR, diubah ke sintaks OpenAlex). Website tidak
mengirim kueri bebas; website hanya memilih salah satu preset:

| Preset | Isi | Tahun |
| --- | --- | --- |
| `umum` (default) | (YouTube / online video / educational video / video sharing platform) AND (classification / categorization) AND (title / description / metadata / tag / keyword / caption) | 2022–2026 |
| `pelabelan` | pelabelan otomatis: labeling/annotation AND automatic / weak supervision / semi-supervised / zero-shot / pseudo-label | 2022–2026 |
| `indonesia` | Indonesian / Bahasa Indonesia / IndoBERT AND YouTube / text classification | 2022–2026 |

Wildcard Scopus (`classif*`) ditulis lengkap karena OpenAlex tidak mendukung `*` (OpenAlex memakai stemming).
Untuk menambah kueri, salin salah satu blok di `api/_kueri.py`.

## Alur

1. **Kueri**: kata kunci topik skripsi (AND/OR)
2. **Crawling kedalaman 0**: cari paper di OpenAlex **dan** Scopus (N teratas dari tiap sumber, default 15, maksimal 25),
   gabungkan, lalu buang duplikat berdasarkan DOI. Scopus memakai kueri aslinya dari kueri.py (TITLE-ABS-KEY).
3. **Crawling kedalaman 1**: ambil daftar referensi tiap paper dan metadatanya dari OpenAlex. Paper hasil Scopus
   dicocokkan ke OpenAlex lewat DOI, karena Scopus API gratis tidak memberikan daftar referensi.
   Referensi dari referensi tidak ditelusuri.
4. **Analisis**:
   - sitasi langsung: paper → referensi
   - ko-sitasi: dua referensi dikutip bersama oleh paper yang sama. Ambang bobot (≥ 1, ≥ 2, ≥ 3, ...) bisa diatur
     di website dan dihitung ulang di browser; jika tidak ada pasangan, website memberi info bobot tertinggi yang ada.
   - kopling bibliografis: dua paper berbagi referensi
   - PageRank pada graf sitasi
5. **Website**: ringkasan angka, paper dengan daftar referensinya, referensi yang dikutip, pasangan ko-sitasi, kopling,
   graf interaktif, dan PageRank. Setiap bagian diberi penjelasan.

## Struktur

| File | Isi |
| --- | --- |
| `api/_bibliometrik.py` | Inti crawling + analisis. Fungsi `norm_doi`, `squash`, `OpenAlex`, `oa_record`, perhitungan ko-sitasi dan kopling diadaptasi dari `sitasi_graph.py` |
| `api/_kueri.py` | Preset kata kunci (backend) |
| `api/index.py` | Backend FastAPI: `POST /api/crawl` (pilih preset), `GET /api/kueri`, `GET /api/health` |
| `crawl_lokal.py` | Crawling dari laptop → `public/data.json` + CSV di `hasil/` |
| `public/index.html` | Website (tema gelap seperti ppw-pagerank, graf force-graph + d3) |
| `public/data.json` | Hasil crawling tersimpan yang ditampilkan saat halaman dibuka |
| `hasil/*.csv` | Tabel paper, referensi per paper, referensi dikutip, ko-sitasi, kopling |

## Jalankan lokal (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python crawl_lokal.py
python -m uvicorn api.index:app --reload
```

Buka http://localhost:8000. Pilihan `crawl_lokal.py`: `--preset pelabelan`, `--n 10`, `--min-kositasi 2`, atau timpa kueri dengan `--query "..." --tahun 2018 2026`.

## Key Scopus

Scopus butuh key Elsevier (sama dengan di paket SLR). Jangan tulis key di kode; isi lewat variabel lingkungan:

- Lokal: `$env:SCOPUS_API_KEY="key_elsevier_anda"` sebelum `crawl_lokal.py` / `uvicorn`
- Vercel: Project → Settings → Environment Variables → `SCOPUS_API_KEY`, lalu Redeploy

Jika key tidak ada atau ditolak (key Elsevier sering hanya diizinkan dari jaringan tertentu), Scopus otomatis dilewati
dan crawling tetap jalan dengan OpenAlex. Statusnya terlihat di website (bagian Kata Kunci) dan di `GET /api/health`.
Hanya OpenAlex: `python crawl_lokal.py --sumber openalex`.

## Kuota OpenAlex

Tanpa API key, OpenAlex hanya memberi kuota kecil per hari (sekitar 100 request) yang dibagi untuk satu alamat IP.
Satu crawling butuh sekitar 5–8 request. Untuk crawling langsung dari website yang sudah di-deploy, sebaiknya buat
key gratis di https://openalex.org/settings/api lalu isi variabel lingkungan `OPENALEX_API_KEY`:

- Lokal: `$env:OPENALEX_API_KEY="key_anda"`
- Vercel: Project → Settings → Environment Variables → `OPENALEX_API_KEY`

Data yang sudah tersimpan di `public/data.json` tetap tampil tanpa key.

## Deploy

**Vercel**: push folder ini ke GitHub, lalu di vercel.com pilih *Add New → Project → Import* repo tersebut → Deploy.
Bisa juga lewat CLI dari folder ini: `vercel` (preview) atau `vercel --prod`.

**Server kampus**:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn api.index:app --host 0.0.0.0 --port 8000
```

# =============================================================================
# _kueri.py — Kueri pencarian (BACKEND). Website hanya memilih salah satu preset di sini.
#
# Diambil dari kueri.py paket SLR (Scopus/WoS), lalu diubah ke sintaks OpenAlex:
#   - OpenAlex tidak mendukung wildcard *, jadi ditulis bentuk lengkapnya
#     (classif* -> classification OR classifier ...). OpenAlex memakai stemming,
#     sehingga bentuk jamak (titles, tags, videos) ikut tertangkap.
#   - TITLE-ABS-KEY / TS  ->  filter title_and_abstract.search (judul + abstrak)
#   - DOCTYPE(ar/cp)      ->  type:article (prosiding di OpenAlex juga bertipe article)
#   - LANGUAGE(english)   ->  language:en
#
# Nama file diawali "_" agar Vercel tidak menganggapnya endpoint.
# Untuk menambah kueri baru, salin salah satu blok lalu ganti isinya.
# =============================================================================

KUERI = {
    # ------------------------------------------------------------------ umum
    "umum": {
        "nama": "Umum: klasifikasi video online berbasis metadata",
        "keterangan": "Kueri utama SLR. Struktur OBJEK (video online/YouTube) AND TUGAS (klasifikasi/kategorisasi) "
                      "AND FITUR (metadata teks: judul, deskripsi, tag, kata kunci, caption).",
        "blok": ["Objek", "Tugas", "Fitur"],
        "tahun": (2022, 2026),
        "query": (
            '("YouTube" OR "online video" OR "educational video" OR "video sharing platform") '
            'AND (classification OR classifier OR categorization OR categorisation) '
            'AND (title OR description OR metadata OR tag OR keyword OR caption)'
        ),
        "asal": (
            'TITLE-ABS-KEY(("YouTube" OR "online video*" OR "educational video*" '
            'OR "video sharing platform*") '
            'AND (classif* OR categoriz* OR categoris*) '
            'AND (title* OR description* OR metadata OR tag OR tags OR keyword* OR caption*)) '
            'AND (DOCTYPE(ar) OR DOCTYPE(cp)) AND LANGUAGE(english)'
        ),
    },
    # ------------------------------------------------------------------ pelabelan otomatis
    "pelabelan": {
        "nama": "Topik: pelabelan otomatis / anotasi data",
        "keterangan": "Untuk bagian pelabelan otomatis pada skripsi: klasifikasi video/teks yang labelnya dibuat "
                      "secara otomatis, weak supervision, semi-supervised, zero-shot, atau pseudo-label.",
        "blok": ["Objek", "Tugas", "Metode"],
        "tahun": (2022, 2026),
        "query": (
            '("YouTube" OR "online video" OR "text classification" OR "topic classification") '
            'AND (labeling OR labelling OR annotation) '
            'AND (automatic OR automated OR "weak supervision" OR "semi-supervised" OR "zero-shot" '
            'OR "pseudo-label" OR "data programming")'
        ),
        "asal": (
            'TITLE-ABS-KEY(("YouTube" OR "online video*" OR "text classification" '
            'OR "topic classification") '
            'AND (label* OR annotat*) '
            'AND (automatic* OR "weak supervision" OR semi-supervis* OR "zero-shot" '
            'OR "pseudo-label*" OR "data programming")) '
            'AND (DOCTYPE(ar) OR DOCTYPE(cp)) AND LANGUAGE(english)'
        ),
    },
    # ------------------------------------------------------------------ bahasa Indonesia
    "indonesia": {
        "nama": "Topik: klasifikasi teks / video berbahasa Indonesia",
        "keterangan": "Fokus bahasa Indonesia: penelitian klasifikasi teks atau video YouTube yang memakai data "
                      "berbahasa Indonesia (termasuk IndoBERT).",
        "blok": ["Bahasa", "Objek"],
        "tahun": (2022, 2026),
        "query": (
            '("Indonesian" OR "Bahasa Indonesia" OR IndoBERT) '
            'AND ("YouTube" OR "online video" OR "text classification" OR "topic classification")'
        ),
        "asal": (
            'TITLE-ABS-KEY(("Indonesian" OR "Bahasa Indonesia" OR IndoBERT) '
            'AND ("YouTube" OR "online video*" OR "text classification" OR "topic classification")) '
            'AND (DOCTYPE(ar) OR DOCTYPE(cp)) AND LANGUAGE(english)'
        ),
    },
}

DEFAULT_PRESET = "umum"


def daftar_preset():
    """Ringkasan semua preset untuk ditampilkan di website."""
    return [{"id": k, "nama": v["nama"], "keterangan": v["keterangan"], "blok": v["blok"],
             "tahun": list(v["tahun"]), "query": v["query"], "asal": v["asal"]} for k, v in KUERI.items()]

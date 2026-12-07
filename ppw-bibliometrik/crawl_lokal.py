# =============================================================================
# crawl_lokal.py — jalankan crawling di laptop, simpan hasilnya untuk website.
#
#   python crawl_lokal.py                         # preset "umum", OpenAlex + Scopus, 15 paper per sumber
#   python crawl_lokal.py --sumber openalex       # hanya OpenAlex
#   python crawl_lokal.py --preset pelabelan      # preset lain: umum / pelabelan / indonesia
#   python crawl_lokal.py --n 10                  # jumlah paper lain
#   python crawl_lokal.py --query "..." --tahun 2018 2026   # timpa kueri preset
#
# Output:
#   public/data.json          -> dibaca oleh website (index.html)
#   hasil/*.csv               -> tabel untuk laporan / Excel
#
# OpenAlex tanpa API key hanya memberi kuota kecil per hari per IP. Kalau habis,
# buat key gratis di https://openalex.org/settings/api lalu:
#   $env:OPENALEX_API_KEY="key_anda"; python crawl_lokal.py
#
# Scopus butuh key Elsevier (sama dengan di paket SLR):
#   $env:SCOPUS_API_KEY="key_elsevier_anda"; python crawl_lokal.py
# Tanpa key / key ditolak, Scopus dilewati dan crawling tetap jalan dengan OpenAlex.
# =============================================================================
import argparse
import csv
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / "api"))

from _bibliometrik import DEFAULT_N, crawl_and_analyze  # noqa: E402
from _kueri import DEFAULT_PRESET, KUERI  # noqa: E402


def wcsv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description="Crawling OpenAlex + analisis ko-sitasi & kopling")
    ap.add_argument("--preset", default=DEFAULT_PRESET, choices=list(KUERI),
                    help="kueri di api/_kueri.py (default: umum)")
    ap.add_argument("--n", type=int, default=DEFAULT_N, help="jumlah paper per sumber (3-25)")
    ap.add_argument("--sumber", nargs="+", default=["openalex", "scopus"], choices=["openalex", "scopus"])
    ap.add_argument("--query", default=None, help="(opsional) timpa kueri preset")
    ap.add_argument("--tahun", type=int, nargs=2, default=None, help="(opsional) timpa tahun preset")
    ap.add_argument("--min-kositasi", type=int, default=2)
    ap.add_argument("--email", default=None, help="email untuk OpenAlex (opsional)")
    args = ap.parse_args()

    data = crawl_and_analyze(args.preset, args.n, args.min_kositasi, query=args.query,
                             years=args.tahun, sources=args.sumber, email=args.email)

    (BASE / "public").mkdir(exist_ok=True)
    (BASE / "public" / "data.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    out = BASE / "hasil"
    out.mkdir(exist_ok=True)
    refs, papers = data["refs"], {p["code"]: p for p in data["papers"]}
    wcsv(out / "paper.csv", ["kode", "judul", "doi", "tahun", "penulis_pertama", "venue", "sumber",
                             "jumlah_referensi", "sitasi_global"],
         [[p["code"], p["title"], p["doi"], p["year"], p["author"], p["venue"], "+".join(p["sources"]),
           p["n_refs"], p["global_cites"]] for p in data["papers"]])
    wcsv(out / "referensi_per_paper.csv",
         ["kode_paper", "doi_paper", "ref_id", "ref_doi", "ref_judul", "ref_tahun", "jumlah_paper_pengutip"],
         [[p["code"], p["doi"], r, refs[r]["doi"], refs[r]["title"], refs[r]["year"], len(refs[r]["citers"])]
          for p in data["papers"] for r in p["refs"]])
    wcsv(out / "referensi_dikutip.csv",
         ["ref_id", "doi", "judul", "penulis_pertama", "tahun", "jumlah_paper_pengutip", "dikutip_oleh",
          "pagerank", "sitasi_global"],
         [[r, refs[r]["doi"], refs[r]["title"], refs[r]["author"], refs[r]["year"], len(refs[r]["citers"]),
           "; ".join(refs[r]["citers"]), refs[r]["pr"], refs[r]["global_cites"]] for r in data["top_refs"]])
    wcsv(out / "kositasi.csv", ["ref_A", "judul_A", "ref_B", "judul_B", "bobot", "dikutip_bersama_oleh"],
         [[x, refs[x]["title"], y, refs[y]["title"], k, "; ".join(b)] for x, y, k, b in data["cocite"]])
    wcsv(out / "kopling.csv", ["paper_A", "judul_A", "paper_B", "judul_B", "ref_bersama", "jaccard"],
         [[a, papers[a]["title"], b, papers[b]["title"], k, j] for a, b, k, j, _ in data["coupling"]])

    s = data["stats"]
    print("")
    for name, info in data["meta"]["source_info"].items():
        print(f"Sumber {name:<9}: {info.get('status')} "
              + (f"| {info.get('found_total')} cocok" if info.get('status') == 'ok' else f"| {info.get('message', '')}"))
    print(f"Paper (kedalaman 0)        : {s['papers']}  (OpenAlex {s['from_openalex']}, Scopus {s['from_scopus']}, "
          f"ada di keduanya {s['overlap']})")
    print(f"Total sitasi (paper->ref)  : {s['total_citations']}")
    print(f"Referensi unik (kedalaman 1): {s['unique_refs']}")
    print(f"Referensi dikutip >= 2     : {s['refs_cited_2plus']}")
    print(f"Pasangan ko-sitasi (>= {args.min_kositasi})   : {s['cocite_pairs']}")
    print(f"Pasangan kopling           : {s['coupling_pairs']}")
    print(f"Request API                : {s['requests']}")
    print(f"\nTersimpan: {BASE / 'public' / 'data.json'} dan folder {out}")


if __name__ == "__main__":
    main()

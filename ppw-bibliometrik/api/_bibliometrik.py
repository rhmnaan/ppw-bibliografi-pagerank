# =============================================================================
# _bibliometrik.py — inti crawling + analisis bibliometrik berbasis graf
#
# Fungsi dasarnya diambil dari sitasi_graph.py (paket SLR) lalu disederhanakan:
# referensi tidak dibaca dari PDF, tetapi langsung dari OpenAlex berdasarkan DOI,
# supaya ringan dan bisa dijalankan di Vercel.
#
# Alur:
#   1. CRAWLING (kedalaman 0): cari paper sesuai kueri di OpenAlex DAN Scopus
#      (N paper dari tiap sumber), gabung, buang duplikat berdasarkan DOI -> paper seed.
#      Paper Scopus dicocokkan ke OpenAlex lewat DOI untuk mendapatkan daftar referensinya.
#   2. CRAWLING (kedalaman 1): ambil daftar referensi (referenced_works) tiap paper,
#      lalu ambil metadata referensi itu (judul, DOI, tahun). Berhenti di sini
#      (referensi dari referensi TIDAK ditelusuri) -> kedalaman crawling = 1.
#   3. ANALISIS:
#        - sitasi langsung   : paper -> referensi (graf berarah)
#        - ko-sitasi         : dua referensi dikutip bersama oleh paper yang sama
#        - kopling bibliografis : dua paper berbagi referensi yang sama
#        - link analysis     : PageRank pada graf sitasi
#
# Nama file diawali "_" agar Vercel tidak menganggapnya sebagai endpoint terpisah.
# =============================================================================
import itertools
import os
import re
import time
import unicodedata
from collections import defaultdict
from datetime import date

import requests

from _kueri import DEFAULT_PRESET, KUERI, daftar_preset

OPENALEX = "https://api.openalex.org/works"

# Kueri disimpan di api/kueri.py (preset). Default = preset "umum".
DEFAULT_QUERY = KUERI[DEFAULT_PRESET]["query"]
DEFAULT_YEARS = KUERI[DEFAULT_PRESET]["tahun"]
DEFAULT_N = 15
MAX_N = 25


# ----------------------------------------------------------------------------- utilitas
# (diambil dari sitasi_graph.py)
def squash(s):
    """Huruf kecil, tanpa aksen, hanya huruf/angka. Dipakai untuk mencocokkan judul."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower())


def norm_doi(d):
    """Samakan bentuk DOI: tanpa https://doi.org/, huruf kecil."""
    if not d:
        return ""
    d = d.strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d.rstrip(".,;)]}>\"'")


def short_id(openalex_url):
    return (openalex_url or "").rsplit("/", 1)[-1]


# ----------------------------------------------------------------------------- OpenAlex
class OpenAlex:
    """Klien kecil OpenAlex (diadaptasi dari sitasi_graph.py, tanpa cache file)."""

    SEL_SEED = ("id,doi,title,publication_year,authorships,cited_by_count,"
                "referenced_works,primary_location,type")
    SEL_REF = "id,doi,title,publication_year,authorships,cited_by_count,primary_location,type"

    def __init__(self, api_key=None, email=None):
        self.s = requests.Session()
        self.api_key = api_key or os.environ.get("OPENALEX_API_KEY") or None
        self.email = email or os.environ.get("OPENALEX_EMAIL") or None
        self.requests_made = 0

    def _get(self, params):
        p = dict(params)
        if self.api_key:
            p["api_key"] = self.api_key
        if self.email:
            p["mailto"] = self.email
        last = None
        for attempt in range(5):
            try:
                r = self.s.get(OPENALEX, params=p, timeout=30)
                self.requests_made += 1
                if r.status_code == 429:
                    msg = r.text.lower()
                    if "boolean" in msg or "a second" in msg:
                        # kueri dengan banyak AND/OR dibatasi 1 request/detik: tunggu lalu ulangi
                        last = "OpenAlex membatasi kecepatan untuk kueri boolean panjang. Coba lagi beberapa detik lagi."
                        time.sleep(1.5 + attempt)
                        continue
                    raise RuntimeError("Kuota harian OpenAlex habis (HTTP 429). "
                                       "Isi OPENALEX_API_KEY atau coba lagi besok.")
                r.raise_for_status()
                time.sleep(0.1)
                return r.json()
            except RuntimeError:
                raise
            except Exception as ex:  # jaringan putus, dsb.
                last = f"Gagal menghubungi OpenAlex: {ex}"
                time.sleep(1.5)
        raise RuntimeError(last or "Gagal menghubungi OpenAlex")

    def search(self, query, n, years):
        flt = (f"title_and_abstract.search:{query},"
               f"publication_year:{years[0]}-{years[1]},"
               f"referenced_works_count:>9,has_doi:true,type:article,language:en")
        d = self._get({"filter": flt, "per-page": n, "sort": "relevance_score:desc",
                       "select": self.SEL_SEED})
        return d.get("results", []), d.get("meta", {}).get("count", 0)

    def by_dois(self, dois):
        """Cari karya OpenAlex dari daftar DOI (untuk paper hasil Scopus). 50 DOI per request."""
        out = {}
        dois = [d for d in dict.fromkeys(dois) if d and "|" not in d and "," not in d]
        for k in range(0, len(dois), 50):
            chunk = dois[k:k + 50]
            d = self._get({"filter": "doi:" + "|".join(chunk), "per-page": 50, "select": self.SEL_SEED})
            for w in d.get("results", []):
                out[norm_doi(w.get("doi") or "")] = w
        return out

    def many(self, ids):
        """Ambil metadata banyak karya sekaligus (100 ID per request)."""
        out = {}
        ids = [short_id(i) for i in ids]
        for k in range(0, len(ids), 100):
            chunk = ids[k:k + 100]
            d = self._get({"filter": "openalex:" + "|".join(chunk), "per-page": 100,
                           "select": self.SEL_REF})
            for w in d.get("results", []):
                out[short_id(w["id"])] = w
        return out


# ----------------------------------------------------------------------------- Scopus
class Scopus:
    """Scopus Search API (gratis dengan key Elsevier). Hanya dipakai untuk MENCARI paper
    (judul, DOI, tahun). Daftar referensinya tetap diambil dari OpenAlex lewat DOI, karena
    Scopus API gratis tidak memberikan daftar referensi.
    Catatan: key Elsevier sering hanya diizinkan dari jaringan tertentu, jadi di server lain
    (misalnya Vercel) bisa ditolak. Kalau gagal, crawling tetap jalan dengan OpenAlex saja."""

    URL = "https://api.elsevier.com/content/search/scopus"

    def __init__(self, api_key=None):
        self.api_key = api_key or os.environ.get("SCOPUS_API_KEY") or None
        self.requests_made = 0

    def search(self, query, n, years):
        if not self.api_key:
            raise RuntimeError("SCOPUS_API_KEY belum diisi")
        r = requests.get(self.URL, params={
            "query": query, "date": f"{years[0]}-{years[1]}", "count": n, "sort": "relevancy",
            "field": "dc:title,prism:doi,prism:coverDate,citedby-count,prism:publicationName,dc:creator",
        }, headers={"X-ELS-APIKey": self.api_key, "Accept": "application/json"}, timeout=30)
        self.requests_made += 1
        if r.status_code in (401, 403):
            try:
                j = r.json()
                txt = (j.get("service-error", {}).get("status", {}).get("statusText")
                       or j.get("error-response", {}).get("error-message") or r.text[:120])
            except Exception:
                txt = r.text[:120]
            raise RuntimeError(f"Scopus menolak key (HTTP {r.status_code}: {txt})")
        if r.status_code == 429:
            raise RuntimeError("Kuota Scopus habis (HTTP 429)")
        r.raise_for_status()
        sr = r.json().get("search-results", {})
        entries = [e for e in sr.get("entry", []) if "error" not in e]
        return entries, int(sr.get("opensearch:totalResults") or 0)


def oa_record(w):
    """Ringkas satu karya OpenAlex (diambil dari sitasi_graph.py)."""
    auth = w.get("authorships") or []
    fa = ""
    if auth:
        name = (auth[0].get("author") or {}).get("display_name") or ""
        fa = name.split()[-1] if name else ""
    src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
    return {
        "id": short_id(w["id"]),
        "doi": norm_doi(w.get("doi") or ""),
        "title": (w.get("title") or "").strip(),
        "year": w.get("publication_year") or "",
        "author": fa,
        "venue": src,
        "global_cites": w.get("cited_by_count") or 0,
    }


# ----------------------------------------------------------------------------- link analysis
def pagerank(nodes, edges, d=0.85, iters=100, tol=1e-9):
    """PageRank sederhana (tanpa numpy) untuk graf berarah.
    edges: list (sumber, tujuan). Node tanpa outlink (dangling) membagi skornya rata."""
    nodes = list(nodes)
    n = len(nodes)
    if n == 0:
        return {}
    out = defaultdict(list)
    for a, b in edges:
        out[a].append(b)
    pr = {v: 1.0 / n for v in nodes}
    for _ in range(iters):
        dangling = sum(pr[v] for v in nodes if not out[v])
        new = {v: (1 - d) / n + d * dangling / n for v in nodes}
        for a in nodes:
            if out[a]:
                share = d * pr[a] / len(out[a])
                for b in out[a]:
                    new[b] += share
        diff = sum(abs(new[v] - pr[v]) for v in nodes)
        pr = new
        if diff < tol:
            break
    return pr


# ----------------------------------------------------------------------------- utama
SOURCES = ("openalex", "scopus")


def crawl_and_analyze(preset=DEFAULT_PRESET, n=DEFAULT_N, min_cocite=2, query=None, years=None,
                      sources=SOURCES, api_key=None, scopus_key=None, email=None, log=print):
    """preset  = kunci di api/_kueri.py. query/years hanya untuk menimpa preset dari CLI.
    n       = jumlah paper yang diambil DARI SETIAP sumber.
    sources = "openalex" dan/atau "scopus". Hasil keduanya digabung, duplikat dibuang (DOI)."""
    if preset not in KUERI:
        raise RuntimeError(f"Preset kueri '{preset}' tidak ada. Pilihan: {', '.join(KUERI)}")
    P = KUERI[preset]
    query = query or P["query"]
    scopus_query = P["asal"] if query == P["query"] else None
    years = tuple(years or P["tahun"])
    n = max(3, min(int(n), MAX_N))
    sources = [s for s in SOURCES if s in (sources or SOURCES)] or ["openalex"]
    oa = OpenAlex(api_key=api_key, email=email)
    sc = Scopus(api_key=scopus_key)
    src_info = {}

    # ---- 1. crawling kedalaman 0: paper seed dari kueri (OpenAlex dan/atau Scopus)
    found = []          # (sumber, work OpenAlex)
    if "openalex" in sources:
        log(f"[1a] Mencari paper di OpenAlex: {query}")
        works, total = oa.search(query, n, years)
        found += [("openalex", w) for w in works]
        src_info["openalex"] = {"status": "ok", "found_total": total, "taken": len(works), "query": query}
        log(f"     {total} paper cocok, diambil {len(works)} teratas")

    if "scopus" in sources:
        if not scopus_query:
            src_info["scopus"] = {"status": "skip", "message": "kueri ditimpa manual, Scopus dilewati"}
        else:
            log(f"[1b] Mencari paper di Scopus: {scopus_query}")
            try:
                entries, total = sc.search(scopus_query, n, years)
                dois = [norm_doi(e.get("prism:doi") or "") for e in entries]
                with_doi = [d for d in dois if d]
                log(f"     {total} paper cocok, diambil {len(entries)} teratas ({len(with_doi)} ber-DOI)")
                # daftar referensi diambil dari OpenAlex berdasarkan DOI
                oa_map = oa.by_dois(with_doi)
                resolved = [oa_map[d] for d in with_doi if d in oa_map]
                no_refs = [w for w in resolved if not w.get("referenced_works")]
                resolved = [w for w in resolved if w.get("referenced_works")]
                found += [("scopus", w) for w in resolved]
                src_info["scopus"] = {
                    "status": "ok", "found_total": total, "taken": len(entries), "query": scopus_query,
                    "with_doi": len(with_doi), "resolved": len(resolved) + len(no_refs),
                    "no_refs": len(no_refs), "used": len(resolved),
                }
                log(f"     {len(resolved)} paper Scopus punya daftar referensi di OpenAlex")
            except Exception as ex:
                # Scopus gagal (key ditolak / kuota / jaringan): lanjut dengan OpenAlex saja
                src_info["scopus"] = {"status": "error", "message": str(ex), "query": scopus_query}
                log(f"     ! Scopus dilewati: {ex}")

    # gabung + buang duplikat (ID OpenAlex / DOI); catat sumbernya
    merged, by_key = [], {}
    for src, w in found:
        key = short_id(w["id"])
        doi = norm_doi(w.get("doi") or "")
        hit = by_key.get(key) or (by_key.get("doi:" + doi) if doi else None)
        if hit:
            if src not in hit["sources"]:
                hit["sources"].append(src)
            continue
        item = {"w": w, "sources": [src]}
        merged.append(item)
        by_key[key] = item
        if doi:
            by_key["doi:" + doi] = item
    if not merged:
        raise RuntimeError("Kueri tidak menemukan paper. Coba preset lain atau tambah jumlah paper.")
    overlap = sum(1 for m in merged if len(m["sources"]) > 1)
    log(f"     Gabungan: {len(merged)} paper unik ({overlap} ditemukan di kedua sumber)")

    papers = []
    for i, m in enumerate(merged, 1):
        w = m["w"]
        rec = oa_record(w)
        rec["code"] = f"P{i:02d}"
        rec["type"] = w.get("type") or ""
        rec["sources"] = m["sources"]
        rec["refs"] = [short_id(r) for r in (w.get("referenced_works") or [])]
        papers.append(rec)

    # ---- 2. crawling kedalaman 1: metadata semua referensi
    all_ids = sorted({r for p in papers for r in p["refs"]})
    log(f"[2] Mengambil metadata {len(all_ids)} referensi (kedalaman 1)")
    meta = oa.many(all_ids)
    refs = {}
    for rid in all_ids:
        if rid in meta:
            refs[rid] = oa_record(meta[rid])
        else:  # OpenAlex tidak mengembalikan metadata (jarang)
            refs[rid] = {"id": rid, "doi": "", "title": f"(metadata tidak tersedia: {rid})",
                         "year": "", "author": "", "venue": "", "global_cites": ""}

    # ---- 3. analisis
    codes = [p["code"] for p in papers]
    pmap = {p["code"]: p for p in papers}
    cites = {p["code"]: list(dict.fromkeys(p["refs"])) for p in papers}

    # siapa mengutip referensi ini (di dalam korpus)
    citers = defaultdict(list)
    for c in codes:
        for rid in cites[c]:
            citers[rid].append(c)

    # keterkaitan antar paper korpus lewat ID/DOI: paper A mengutip paper B (B juga seed)
    seed_by_id = {p["id"]: p["code"] for p in papers}
    seed_by_doi = {p["doi"]: p["code"] for p in papers if p["doi"]}
    direct = []
    for c in codes:
        for rid in cites[c]:
            tgt = seed_by_id.get(rid) or seed_by_doi.get(refs[rid]["doi"])
            if tgt and tgt != c:
                direct.append([c, tgt])

    # kopling bibliografis: dua paper berbagi referensi
    coupling = []
    for a, b in itertools.combinations(codes, 2):
        sa, sb = set(cites[a]), set(cites[b])
        shared = sa & sb
        if shared:
            coupling.append([a, b, len(shared), round(len(shared) / len(sa | sb), 4), sorted(shared)])
    coupling.sort(key=lambda x: (-x[2], x[0], x[1]))

    # ko-sitasi: dua referensi dikutip bersama oleh >= min_cocite paper
    multi = sorted([r for r, s in citers.items() if len(s) >= 2], key=lambda r: (-len(citers[r]), r))
    cocite = []
    for x, y in itertools.combinations(multi, 2):
        both = sorted(set(citers[x]) & set(citers[y]))
        if len(both) >= min_cocite:
            cocite.append([x, y, len(both), both])
    cocite.sort(key=lambda t: (-t[2], t[0], t[1]))
    # jumlah seluruh pasangan ko-sitasi berbobot >= 1 (dihitung, tidak disimpan semua)
    cocite_all = sum(len(v) * (len(v) - 1) // 2 for v in cites.values())

    # link analysis: PageRank pada graf sitasi (paper -> referensi)
    edges = [(c, rid) for c in codes for rid in cites[c]]
    pr = pagerank(codes + all_ids, edges)
    top_pr = sorted(all_ids, key=lambda r: -pr[r])[:15]

    total_citations = len(edges)
    stats = {
        "papers": len(papers),
        "total_citations": total_citations,
        "unique_refs": len(all_ids),
        "refs_cited_2plus": len(multi),
        "cocite_pairs": len(cocite),
        "cocite_pairs_all": cocite_all,
        "coupling_pairs": len(coupling),
        "direct_links": len(direct),
        "avg_refs": round(total_citations / len(papers), 1),
        "found_total": sum(v.get("found_total", 0) for v in src_info.values()),
        "from_openalex": sum(1 for p in papers if "openalex" in p["sources"]),
        "from_scopus": sum(1 for p in papers if "scopus" in p["sources"]),
        "overlap": overlap,
        "requests": oa.requests_made + sc.requests_made,
    }
    log(f"[3] Selesai: {stats}")

    used = [s for s in sources if src_info.get(s, {}).get("status") == "ok"]
    return {
        "meta": {
            "preset": preset, "preset_name": P["nama"], "blocks": P["blok"],
            "query": query, "query_origin": P["asal"] if query == P["query"] else "",
            "n": n, "years": list(years), "min_cocite": min_cocite,
            "date": date.today().isoformat(), "depth": 1,
            "sources_requested": sources, "sources_used": used, "source_info": src_info,
            "source": " + ".join({"openalex": "OpenAlex", "scopus": "Scopus"}[s] for s in used)
                      + " · referensi dari OpenAlex",
        },
        "presets": daftar_preset(),
        "stats": stats,
        "papers": [{**{k: p[k] for k in ("code", "id", "doi", "title", "year", "author", "venue",
                                         "global_cites", "type", "sources")},
                    "refs": cites[p["code"]], "n_refs": len(cites[p["code"]])} for p in papers],
        "refs": {rid: {**refs[rid], "citers": citers[rid], "pr": round(pr[rid], 6)} for rid in all_ids},
        "top_refs": multi,
        "cocite": cocite,
        "coupling": coupling,
        "direct": direct,
        "top_pagerank": top_pr,
        "paper_pagerank": {c: round(pr[c], 6) for c in codes},
    }

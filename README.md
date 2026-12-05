# SMP Plugins — Website

Situs katalog statis untuk plugin SMP (Purpur 26.3 / Java 25). Isinya
dibuat otomatis dari dokumentasi di repo privat `Minecraft-project`
(folder `plugins/`), lalu dipublikasikan lewat GitHub Pages.

## Isi

- `index.html` — katalog 10 plugin + tombol Install
- `plugins/*.html` — halaman wiki tiap plugin (fitur, perintah, config)
- `placeholders.html` — referensi semua placeholder (bisa dicari)
- `changelog.html` — riwayat versi tiap plugin
- `downloads/*.jar` — jar yang bisa diunduh langsung
- `assets/` — CSS, JS, favicon (tanpa CDN)

## Build ulang

Semua halaman digenerate oleh `build.py` (Python 3, tanpa dependensi):

```bash
python3 build.py
```

Sumber konten: `../plugins/wiki/*.md`, `../plugins/PLACEHOLDERS.md`,
`../plugins/CHANGELOG.md`, dan jar di `../plugins/`. Setelah wiki atau jar
diperbarui, jalankan `build.py` lagi lalu commit hasilnya.

## Deploy

Repo ini di-push ke repo publik `Minecraft-project-web`; GitHub Pages
melayani branch `main` dari root. File `.nojekyll` memastikan folder dan
file jar disajikan apa adanya.

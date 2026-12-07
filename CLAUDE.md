# Asisten Reservasi — Take-home AI Engineer

Konteks proyek untuk Claude/agent. Baca ini dulu sebelum mulai kerja.

## Sumber utama
- Aturan kerja repo (perintah, rules, workflow): @AGENTS.md
- Brief tes: `02-ai-engineer-brief.md` (versi Indonesia: `02-ai-engineer-brief.id.md`)
- PRD: `docs/prd.md` · Arsitektur (sumber kebenaran desain): `docs/architecture.md` · Task: `docs/roadmap.md`
- Visual desain (versi Indonesia, nama node lama): `docs/desain-asisten-reservasi.html`
- Docs, kode, dan commit ditulis bahasa Inggris; ngobrol dengan Rozi tetap bahasa Indonesia.
- Package manager: uv (`uv sync`, lockfile `uv.lock`).

## Keputusan yang sudah final (jangan diusulkan ulang)
- **Pakai LLM asli (DeepSeek), tanpa fake model.** API key milik Rozi. Jangan sarankan fake model / mock LLM lagi.
- **Tools asli di SQLite** (`slots`, `bookings` dengan `request_id UNIQUE`, `handoffs`). Perilaku tetap mengikuti kontrak fixture di brief.
- **Di-deploy live di server milik Rozi.** Reviewer cukup buka link UI (Chainlit) dan testing dari situ; mereka tidak perlu API key atau setup lokal.
- **Pakai agent (LangChain `create_agent`), bukan LLM sekali panggil.** Agent memutuskan sendiri kapan cari aturan, kapan jawab, dan kapan bilang tidak tahu. Gerbang tetap di kode: setiap tool call divalidasi, `createBooking` hanya jalan kalau ada tawaran yang sudah disetujui dengan field yang sama, ada batas loop (`recursion_limit`).
- **Jawaban aturan wajib terverifikasi:** agent mengutip ID kalimat/dokumen, lalu kode mengecek kutipan itu benar-benar ada di hasil retrieve. Kutipan palsu atau tidak ada kutipan → jawab tidak tahu.
- **Retrieval sederhana:** filter tenant + venue dari token, BM25 per kalimat. Tidak pakai hybrid search / rerank / vector DB (dokumen cuma 3).
- Penyimpangan dari brief (brief minta fake model deterministik) dicatat jujur di README sebagai trade-off yang disengaja.

## Stack
- UI: Chainlit (login demo per tenant: guest-a / guest-b, plus sessionId)
- Tracing & eval: LangSmith (lokal lengkap; server di-redact, tanpa teks tamu)
- Orkestrator: LangGraph, satu StateGraph, checkpoint `thread_id = tenant:sessionId`
- LLM: DeepSeek (hanya mengusulkan; gerbang validasi di kode yang memutuskan)
- Retrieval: BM25 lokal, filter tenant + venue
- Output selalu: `{answer, sourceDocumentIds, actionStatus, handoffReason}`

## Gaya kerja
- Bahasa Indonesia santai, panggil "bro".
- Istilah teknis tetap Inggris, jelaskan singkat saat pertama muncul.

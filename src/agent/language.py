"""Pick the reply language (English or Indonesian) from the guest's own words.

Code-written replies (don't know, offers, rejections, handoffs) must match the
guest's language. The LLM's ``language`` label is not reliable enough for that
(it defaults to English and is sometimes left out), so code decides from the
guest's latest message. A message with no clear signal (``yes``, ``Sam``,
``19:00``) falls back to the guest's earlier messages, then to the LLM label.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from agent.state import Language

# Common Indonesian words, including casual chat forms. Yes-words are left
# out on purpose: "ya" / "ok" alone say nothing about the language.
ID_WORDS = frozenset(
    """
    yang dan di ke dari ini itu apa apakah siapa kapan dimana mana berapa bagaimana
    gimana kenapa mengapa bisa boleh ada tidak tak gak nggak ga enggak engga belum
    sudah udah saya aku kamu anda kami kita mau ingin pengen pesan pesen reservasi
    meja jam untuk buat dengan orang malam siang pagi sore besok lusa hari tanggal
    makan minum tolong jawab bahasa saja aja dong deh sih kok juga atau tapi kalau
    kalo harus atas nama tempat restoran buka tutup terima kasih makasih selamat
    halo hai lagi ganti ubah batal batalkan jadi sama punya tentang aturan anjing
    hewan peliharaan parkir ruang ruangan pribadi kebijakan berlaku sampai mulai
    tanya bertanya tahu tau info informasi presiden siapakah adalah ialah tolong
    bantu bantuan cari carikan semua apa-apa berapakah tersedia kosong penuh
    """.split()
)

ENGLISH_WORDS = frozenset(
    """
    the a an is are was were what who when where which how why can could would do
    does did you your i me my we our us please book booking reserve reservation
    table for with at on to of and or but have has time dinner lunch breakfast
    tonight tomorrow today name people persons party allow allowed there it this
    that change cancel thanks thank hello hi open opening close closing policy
    private room dogs pets about tell answer language english any many much
    available need want like know president
    """.split()
)

_WORD = re.compile(r"[a-z]+(?:-[a-z]+)?")


def detect(text: str) -> Language | None:
    """Return "id" or "en" when the text clearly leans one way, else None."""
    words = _WORD.findall(text.lower())
    id_score = sum(w in ID_WORDS for w in words)
    en_score = sum(w in ENGLISH_WORDS for w in words)
    if id_score > en_score:
        return "id"
    if en_score > id_score:
        return "en"
    return None


def guest_language(guest_texts: Sequence[str], fallback: str | None = None) -> Language:
    """Language of the guest's latest clear message; else ``fallback``; else English.

    ``guest_texts`` is the thread's guest messages, oldest first.
    """
    for text in reversed(guest_texts):
        found = detect(text)
        if found is not None:
            return found
    return fallback if fallback in ("en", "id") else "en"  # type: ignore[return-value]

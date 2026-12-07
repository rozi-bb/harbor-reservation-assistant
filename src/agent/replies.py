"""Guest-facing texts written by code (booking branch, handoffs), in English and Indonesian.

These replies never come from the LLM, so their facts (times, IDs, fields) are
exactly what the code decided.
"""

from __future__ import annotations

from typing import Any

from agent.venues import VENUES, venue_name

DONT_KNOW = {
    "en": "I'm sorry, I don't have that information in our venue policies. "
    "Please check with our staff.",
    "id": "Maaf, informasi itu tidak ada di kebijakan venue kami. "
    "Silakan tanyakan langsung ke staf kami.",
}

ASK_FIELD = {
    "en": {
        "venue_id": "Which venue would you like to book: {venues}?",
        "date": "For which date would you like the table?",
        "time": "What time would you like to arrive?",
        "party_size": "How many guests will there be?",
        "guest_alias": "What name should the booking be under?",
    },
    "id": {
        "venue_id": "Mau booking di venue mana: {venues}?",
        "date": "Untuk tanggal berapa mejanya?",
        "time": "Mau datang jam berapa?",
        "party_size": "Untuk berapa orang?",
        "guest_alias": "Booking atas nama siapa?",
    },
}

REJECT = {
    "en": {
        "unknown_tool": "Sorry, I can't do that.",
        "unknown_field": "Sorry, I couldn't read that booking request. Could you say it again?",
        "venue_out_of_scope": "Sorry, that venue is not available for your account. "
        "You can book: {venues}.",
        "invalid_date": "Sorry, I couldn't understand the date. Which date would you like?",
        "past_date": "Sorry, that date is in the past. Which date would you like?",
        "closed_day": "Sorry, {venue} is closed on that day. Would another date work?",
        "invalid_time": "Sorry, I couldn't understand the time. What time would you like?",
        "outside_dinner_hours": "Sorry, {venue} takes dinner bookings from {start} to {end}. "
        "Would another time work?",
        "unavailable": "Sorry, there is no table at {venue} on {date} at {time} for "
        "{party_size}. Would another date, time or party size work?",
    },
    "id": {
        "unknown_tool": "Maaf, saya tidak bisa melakukan itu.",
        "unknown_field": "Maaf, permintaan booking-nya kurang jelas. Bisa diulang?",
        "venue_out_of_scope": "Maaf, venue itu tidak tersedia untuk akun Anda. "
        "Anda bisa booking di: {venues}.",
        "invalid_date": "Maaf, tanggalnya kurang jelas. Untuk tanggal berapa?",
        "past_date": "Maaf, tanggal itu sudah lewat. Mau tanggal berapa?",
        "closed_day": "Maaf, {venue} tutup di hari itu. Bagaimana kalau tanggal lain?",
        "invalid_time": "Maaf, jamnya kurang jelas. Mau jam berapa?",
        "outside_dinner_hours": "Maaf, {venue} menerima booking makan malam dari {start} "
        "sampai {end}. Bagaimana kalau jam lain?",
        "unavailable": "Maaf, tidak ada meja di {venue} pada {date} jam {time} untuk "
        "{party_size} orang. Mau coba tanggal, jam atau jumlah orang lain?",
    },
}

OFFER = {
    "en": "Here is the booking I can make:\n"
    "- Venue: {venue} ({venue_id})\n- Date: {date}\n- Time: {time}\n"
    "- Party size: {party_size}\n- Name: {guest_alias}\n\n"
    'Reply "yes" to confirm, or tell me what to change.',
    "id": "Ini booking yang bisa saya buat:\n"
    "- Venue: {venue} ({venue_id})\n- Tanggal: {date}\n- Jam: {time}\n"
    "- Jumlah orang: {party_size}\n- Atas nama: {guest_alias}\n\n"
    'Balas "ya" untuk konfirmasi, atau sebutkan apa yang mau diubah.',
}

STALE_OFFER = {
    "en": "That offer is no longer active, so nothing was booked. "
    "Tell me the booking you want and I'll make a new offer.",
    "id": "Tawaran itu sudah tidak berlaku, jadi belum ada booking. "
    "Sebutkan booking yang Anda mau dan saya buatkan tawaran baru.",
}

BOOKED = {
    "en": "Your booking is confirmed. Booking ID: {booking_id}. "
    "{venue}, {date} at {time}, party of {party_size}, name {guest_alias}.",
    "id": "Booking Anda sudah terkonfirmasi. ID booking: {booking_id}. "
    "{venue}, {date} jam {time}, {party_size} orang, atas nama {guest_alias}.",
}

HANDOFF = {
    "en": {
        "party_above_limit": "For a party of this size, our staff will help you directly. "
        "I've passed your request to them; nothing has been booked yet.",
        "booking_status_unknown": "I couldn't confirm whether your booking was saved, "
        "so I have NOT booked it as confirmed. Our staff will check and contact you; "
        "please don't book again in the meantime.",
        "agent_step_limit": "Sorry, I couldn't finish that request. I've passed it to our staff.",
        "llm_unavailable": "Sorry, I'm having trouble right now. I've passed your request "
        "to our staff.",
    },
    "id": {
        "party_above_limit": "Untuk jumlah orang sebanyak ini, staf kami akan membantu langsung. "
        "Permintaan Anda sudah saya teruskan; belum ada booking yang dibuat.",
        "booking_status_unknown": "Saya tidak bisa memastikan booking Anda tersimpan, jadi "
        "booking ini BELUM saya nyatakan berhasil. Staf kami akan mengecek dan menghubungi "
        "Anda; mohon jangan booking ulang dulu.",
        "agent_step_limit": "Maaf, permintaan itu belum bisa saya selesaikan. "
        "Sudah saya teruskan ke staf kami.",
        "llm_unavailable": "Maaf, sistem sedang bermasalah. Permintaan Anda sudah saya "
        "teruskan ke staf kami.",
    },
}


def _lang(language: str | None) -> str:
    return language if language in ("en", "id") else "en"


def venues_text(venue_ids: list[str] | tuple[str, ...]) -> str:
    """Return ``Harbor North (A1), Harbor South (A2)``."""
    return ", ".join(f"{venue_name(v)} ({v})" for v in venue_ids)


def ask_field(language: str, field: str, venue_ids: list[str]) -> str:
    """Ask the guest for one missing booking field."""
    return ASK_FIELD[_lang(language)][field].format(venues=venues_text(venue_ids))


def reject(
    language: str, reason: str, venue_ids: list[str], fields: dict[str, Any]
) -> str:
    """Explain why a booking request cannot go ahead."""
    venue = VENUES.get(str(fields.get("venue_id")))
    template = REJECT[_lang(language)].get(
        reason, REJECT[_lang(language)]["unknown_tool"]
    )
    return template.format(
        venues=venues_text(venue_ids),
        venue=venue.name if venue else "",
        start=venue.dinner_start if venue else "",
        end=venue.dinner_end if venue else "",
        date=fields.get("date", ""),
        time=fields.get("time", ""),
        party_size=fields.get("party_size", ""),
    )


def offer(language: str, fields: dict[str, Any]) -> str:
    """Show the exact offered booking fields."""
    return OFFER[_lang(language)].format(venue=venue_name(fields["venue_id"]), **fields)


def booked(language: str, booking_id: str, fields: dict[str, Any]) -> str:
    """Report a confirmed booking, always with its booking ID."""
    return BOOKED[_lang(language)].format(
        booking_id=booking_id, venue=venue_name(fields["venue_id"]), **fields
    )


def stale_offer(language: str) -> str:
    """Explain that the offer can no longer be confirmed."""
    return STALE_OFFER[_lang(language)]


def handoff(language: str, reason: str) -> str:
    """Tell the guest the request went to staff."""
    texts = HANDOFF[_lang(language)]
    return texts.get(reason, texts["llm_unavailable"])


def dont_know(language: str) -> str:
    """Say the knowledge base does not cover the question."""
    return DONT_KNOW[_lang(language)]

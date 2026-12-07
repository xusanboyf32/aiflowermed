# aiflowermed — arxitektura

Barg rasmidan pomidor kasalligini aniqlaydi, rasmiy preparatlar va dozalarni ko'rsatadi,
AI chat orqali agronom kabi tushuntiradi. Model ishonmasa — haqiqiy agronom javob beradi.

## Asosiy tamoyil

> Model kasallikni **aniqlaydi**, bilim bazasi to'g'ri ma'lumotni **beradi**, LLM esa faqat uni **tushuntiradi**.

| Nima | Kim hal qiladi | Nega LLM emas |
|---|---|---|
| Kasallik nomi | ONNX model (yoki agronom) | LLM rasmni ko'rmaydi |
| Belgilar, davolash qadamlari, preparatlar | Kartochka (YAML, agronom tasdiqlagan) | LLM to'qib chiqarishi mumkin |
| Dozalar | Kartochka → kod javob oxiriga **so'zma-so'z** qo'shadi | LLM raqamni buzadi (sinovda "20–30 sm" buzilgan) |
| Tushuntirish, savol-javob | LLM (Groq) | — shu uning ishi |

## Papkalar (hozirgi holat)

```
app/
├── api/v1/          HTTP: diagnoses, auth, conversations, notifications (+ /health)
├── api/uploads.py   rasmlarni o'qish va tekshirish (ikkala endpoint uchun umumiy)
├── ai/vision/       sifat tekshiruvi, ONNX klassifikator, model pasporti (SHA-256)
├── auth/            parollar (argon2id), JWT, refresh token, throttle, cookie
├── bot/             agronom Telegram boti (aiogram 3): xabarlar, javob oqimi, notifier (outbox)
├── chat/            suhbat servisi, xabar oqimi (SSE), prompt, RAG topilmalari, limit, agronom→chat
├── core/            sozlamalar (pydantic-settings, AIFM_*), xatolar
├── db/              SQLAlchemy modellar, sessiya, Alembic migratsiyalar (0001–0009), sxema tekshiruvi
├── domain/          Pydantic sxemalar, kasallik/agronom belgilari
├── i18n/            lotin ↔ kirill (preparat nomlari o'girilmaydi)
├── knowledge/       kartochkalar (+ dozalar), qidiruv (trigram TF-IDF)
├── llm/             provayderlar (Groq, Gemini, Fake), zaxira va qayta urinish
├── repositories/    bazaga murojaat (tashxis, user, token, throttle, suhbat, bildirishnoma)
├── services/        tashxis servisi (CPU ishi thread'da, I/O async)
└── storage/         rasmlarni diskda saqlash (path traversal'dan himoyalangan)
frontend/            React + TypeScript + Vite + Tailwind (api klienti, auth, sahifalar, testlar)
knowledge/diseases/  10 ta kartochka (YAML) — git'da, PR orqali o'zgaradi, CI tekshiradi
ml/                  OFFLINE: dataset, o'qitish (PyTorch/timm), baholash, ONNX eksport
models/              eksport qilingan model + pasport (sinflar, preprocessing, SHA-256)
tests/               unit, integration (SQLite va PostgreSQL), evals (qidiruv sifati)
```

`ml/` va `app/` faqat `models/` orqali bog'lanadi: model qayta o'qitilsa, backend kodi o'zgarmaydi.

## Ma'lumot qayerda

| Ma'lumot | Qayerda | Nega |
|---|---|---|
| Foydalanuvchi, tokenlar, tashxislar, suhbatlar, bildirishnomalar | PostgreSQL | Tranzaksiya, qulflar, CHECK/FK cheklovlari |
| Kasallik kartochkalari va dozalar | `knowledge/diseases/*.yaml` | Versiyalanadi, PR orqali tekshiriladi, testlar sifatini qo'riqlaydi |
| Rasmlar | Disk (`storage/`), bazada faqat manzil | Baza kichik qoladi; keyin S3/MinIO bilan almashtiriladi |

## 1. Rasm yo'li

```
Rasm(lar) 1–5 ta → hajm/son tekshiruvi
  → sifat: xira, qorong'i, meva (barg emas) → 422 "qayta oling" (qaysi rasm, nima muammo)
  → ONNX model (thread'da, event loop bloklanmaydi) → top-3 + ishonch
  → ishonch ≥ 0.70 → "diagnosed": kartochka + dozalar
  → ishonch < 0.70 → "pending_review": kasallik nomi KO'RSATILMAYDI, bot agronomga yuboradi
       agronom javobi → bitta tranzaksiyada: tashxis + chatga xabar + bildirishnoma
```

## 2. Chat yo'li

```
Savol (yoki rasm + izoh)
  → tekshiruvlar oqimdan OLDIN: egasi (IDOR → 404), LLM sozlanganmi, kunlik limit (429)
  → rasm bo'lsa: tashxis (1-yo'l), xabar diagnosis_id bilan saqlanadi
  → kontekst:
       - suhbatdagi oxirgi tashxis (model yoki agronom xulosasi) — birinchi o'rinda
       - qidiruv: savol bo'yicha kartochkalar (topilmasa — oldingi savollar bilan birga)
       - qoidalar (prompt v9): faqat agronomiya, doza yozma, rasmni ta'riflama, injection'ga bo'ysunma
  → LLM javobi so'zma-so'z (SSE: start → delta… → done | error)
  → davolash so'ralgan va kasallik ANIQ bo'lsa → kod dozalar jadvalini qo'shadi
  → javob bazaga saqlanadi (mijoz chiqib ketsa ham — "failed" + yozilgan qismi)
```

## Muhim qarorlar

| Qaror | Sabab |
|---|---|
| Refresh token httpOnly cookie'da, bazada sha256 | JS o'g'irlay olmaydi; baza o'g'irlansa ham token tiklanmaydi |
| Refresh rotatsiya + qayta ishlatilsa butun oila bekor | O'g'irlangan token aniqlanadi |
| `SELECT … FOR UPDATE` (agronom javobi, refresh) | Ikki so'rov bir vaqtda kelsa, biri ikkinchisini o'chirib yubormaydi |
| Begona suhbat → 404 (403 emas) | "Bunday suhbat bor" degan ma'lumot ham sizmaydi |
| Oqim alohida DB sessiyasida | Endpoint qaytgach so'rov sessiyasi yopiladi, javob esa hali yozilmoqda |
| Ishonch past → nom ko'rsatilmaydi | Noto'g'ri tashxis noto'g'ri davolashga olib keladi |
| Ikki kartochka mos kelsa — dozasiz | Noto'g'ri kasallik dozasini berib qo'ymaslik |
| Kunlik limit — Toshkent kuni, bizning xatolar sanalmaydi | Pul/limit himoyasi, foydalanuvchi aybsiz jazolanmaydi |
| Dozalar manba havolasi bilan, CI tekshiradi | Manbasiz raqam kartochkaga kira olmaydi |

## Cheklovlar (ochiq aytilgan)

- Model PlantVillage (laboratoriya rasmlari)da o'qitilgan: testda 99.9%, dala rasmlarida aniqlik **hali o'lchanmagan**.
- Dozalar Rossiya/Polsha davlat ro'yxatlaridan; O'zbekiston qadoqlari bilan solishtirilmagan — har javobda "yorliqqa amal qiling".
- Bildirishnomalar polling bilan (frontend so'rab turadi); WebSocket/push keyinroq.
- Bot holati (FSM) xotirada — bot qayta ishga tushsa, yarim qolgan javob yo'qoladi.

## Keyingi bosqichlar

1. Frontend: ✅ poydevor, auth, profil, chat (SSE oqimi, rasm, tashxis, dozalar), bildirishnomalar; keyin PWA
2. Deploy: Docker, CD, `pg_dump` zaxira, monitoring, `uvicorn --proxy-headers`
3. Dala rasmlari bilan baholash → model v2 (agronom belgilagan rasmlar asosida)
4. Yangi ekinlar: kartoshka, bodring, qalampir

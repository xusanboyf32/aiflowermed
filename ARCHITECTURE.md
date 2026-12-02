# aiflowermed — Aqlli agronom

Barg yoki meva rasmidan sabzavot kasalligini aniqlaydi, O'zbekistonda ro'yxatdan
o'tgan va sotiladigan preparatlarni tavsiya qiladi, AI chat orqali preparatlar
haqidagi savollarga javob beradi.

## Asosiy tamoyil

> Model kasallikni **aniqlaydi**, baza to'g'ri ma'lumotni **beradi**,
> LLM esa faqat uni **tushuntiradi**.

LLM hech qachon preparat nomi yoki dozani o'zidan to'qimaydi. Hamma fakt bazadan keladi.

## Ikki dunyo: online va offline

| | `ml/` — offline | `app/` — online |
|---|---|---|
| Qachon ishlaydi | Model o'qitilganda (Colab, kerak bo'lganda) | Har doim, foydalanuvchi so'rovida |
| Nima qiladi | Dataset → o'qitish → baholash → ONNX eksport | Rasm qabul qilish → inference → javob |
| Natijasi | `models/*.onnx` fayllar | API javoblari |

Ular faqat `models/` papkasi orqali bog'lanadi. Shuning uchun model qayta o'qitilsa,
backend kodi o'zgarmaydi: faqat yangi `.onnx` fayl qo'yiladi.

## Papkalar

```
aiflowermed/
├── app/                    ONLINE — FastAPI backend
│   ├── core/               config (pydantic-settings), logging, xavfsizlik (JWT)
│   ├── api/v1/             routerlar: diagnosis, chat, preparations, auth, admin
│   ├── domain/             Pydantic sxemalar, biznes tushunchalar (Diagnosis, Disease, Preparation)
│   ├── services/           biznes mantiq: DiagnosisService, ChatService
│   ├── repositories/       DB bilan ishlash (Repository pattern → testda in-memory)
│   ├── db/                 SQLAlchemy modellar, sessiya, Alembic migratsiyalar
│   ├── ai/
│   │   ├── vision/         rasm sifati, 1-model (qism + sabzavot), 2-model (kasallik), ONNX Runtime
│   │   ├── llm/            LLM klient, promptlar, structured output, guardrails
│   │   ├── rag/            chunking, embedding, pgvector'dan qidirish
│   │   └── tools/          chat vositalari: kasallik_kartochkasi, preparat_qidirish, yorliqni_oqish
│   └── workers/            Celery vazifalari (og'ir inference va LLM ishlari)
│
├── ml/                     OFFLINE — model o'qitish
│   ├── data/raw/           yuklab olingan datasetlar (PlantVillage, PlantDoc ...) — gitga kirmaydi
│   ├── data/processed/     tozalangan, train/val/test ga bo'lingan
│   ├── data/field_test/    FAQAT haqiqiy dala rasmlari — modelning haqiqiy imtihoni
│   ├── notebooks/          Colab tajribalar
│   ├── training/           o'qitish skriptlari (PyTorch + timm)
│   ├── evaluation/         F1, confusion matrix, calibration
│   └── export/             PyTorch → ONNX
│
├── models/                 eksport qilingan modellar + ularning versiyalari
│
├── knowledge/              BILIMLAR — dasturning eng qimmatli qismi
│   ├── diseases/           kasallik kartochkalari (YAML), agronom tasdiqlagan
│   ├── preparations/       preparatlar katalogi manbasi (rasmiy ro'yxat + savdo nomlari)
│   └── documents/          CABI va boshqa qo'llanmalar (RAG uchun)
│
├── tests/
│   ├── unit/               servislar, model mock bilan
│   ├── integration/        API + haqiqiy DB (testcontainers)
│   └── evals/              model aniqligi va LLM javob sifati testlari
│
└── scripts/                bir martalik: katalogni bazaga yuklash, kartochkalarni import qilish
```

## Ma'lumot qayerda saqlanadi

| Ma'lumot | Qayerda | Nega |
|---|---|---|
| Preparatlar (nom, modda, doza, kutish muddati) | PostgreSQL jadval | Aniq fakt → aniq SQL so'rov |
| Kasallik kartochkalari | PostgreSQL (manbasi `knowledge/diseases/*.yaml`) | Versiyalanadi, agronom tahrirlaydi |
| Qo'llanma matnlari | pgvector | Ma'noga qarab qidirish (RAG) |
| Rasmlar | MinIO (S3) | Katta fayllar DB'da saqlanmaydi |
| Natija keshi | Redis | Bir xil rasm qayta kelsa |

## Rasm yo'li

```
Rasm → sifat tekshiruvi (xira/qorong'i → "qayta oling")
     → 1-model: barg/meva? qaysi sabzavot? yoki "o'simlik emas"
     → 2-model: shu sabzavot + qism bo'yicha kasallik (top-3 + ishonch)
     → ishonch past → agronom navbatiga
     → kasallik kartochkasi + mos preparatlar (SQL)
     → LLM o'zbekcha tushuntiradi (faqat shu ma'lumotdan)
```

## Chat yo'li

```
Savol → guardrail (mavzudan tashqari → rad)
      → LLM vosita tanlaydi (tool calling):
          kasallik_kartochkasi | preparat_qidirish | yorliqni_oqish | bilim_bazasidan_qidirish
      → javob + manba
```

## Qurish bosqichlari

0. **Tajriba** — Colab'da pomidor modeli, dala rasmlarida aniqlik o'lchanadi
1. **Yadro** — FastAPI + ONNX inference + rasm yuklash
2. **Bilim** — kartochkalar, preparatlar katalogi, LLM tushuntirish, RAG chat
3. **Inson** — auth, tarix, agronom paneli, fikr-mulohaza
4. **Production** — MLflow, monitoring, testlar, CI/CD, deploy
5. **Kengaytirish** — kartoshka, bodring, qalampir → qolganlari; meva modellari

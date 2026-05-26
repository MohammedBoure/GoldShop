# Baseline تحليل نطاق موردي `Credit Fournisseurs 2026.xls`

## حدود هذه المرحلة

تنفذ هذه المرحلة baseline للقراءة فقط قبل أي استيراد أو تعديل للأرصدة.
الأداة الجديدة لا تنشئ موردا ولا رصيدا ولا حركة في `SupplierTransactions`،
ولا تستورد طبقة قاعدة البيانات. الغرض منها هو إنتاج تقرير مراجعة يحدد
الأوراق المرشحة لمسار الموردين والأوراق المستبعدة أو المحتاجة إلى mapping.

تبقى الأوراق `TPE`, `TPE H1`, `OR Casse 2023`, `BONO`,
`Appartement Delly Ibrahim`, `Marchandise H1`, `H2s NV` و`XADV 750`
خارج مسار الموردين دائما في هذا التحليل.

## الوضع التقني الموجود

| الجزء | المسار الحالي | الملاحظة في سياق الاستبدال |
| --- | --- | --- |
| تعريف المورد وأرصدة البداية | `database/supplier_manager.py`, `Suppliers`, `PartnerInitialBalances` | يدعم المورد ورصيد المال/الذهب/الفضة، ولا يقرأ ملف Excel |
| دفتر الحركات | `SupplierTransactions`, `database/supplier_transaction_manager.py` | يدعم الحركات القديمة والجديدة، لكنه ليس staging أو import |
| الرصيد المجمع | `database/base/views_indexes.py` (`SupplierBalanceView`) | يجمع الأرصدة الحالية حسب المورد، دون حساب فرعي `LOCAL/IMPORT` |
| واجهة المورد | `ui/widgets/partners/suppliers_view.py`, `supplier_dialogs.py` | تسجل المورد والحركات التشغيلية مباشرة |
| الاختبارات القائمة | `test/suppliers/test_manager.py`, `test_database_workflows.py` | تغطي السجل الحالي والتسويات، لا تحليل `.xls` قبل هذه المرحلة |

لا يغير baseline المخطط أو سلوك الواجهة، ولذلك لا يحتاج migration ولا يلمس
التوافق الحالي مع العملاء أو المبيعات أو الحرفيين أو الخزنة.

## محلل النطاق

المحلل موجود في:

```text
scripts/maintenance/analyze_supplier_workbook.py
```

تم التحقق في بيئة التطوير الحالية من توفر `xlrd 2.0.2` الذي يقرأ صيغة
`.xls` القديمة.

تشغيل تقرير JSON إلى ملف مؤقت:

```powershell
python -m scripts.maintenance.analyze_supplier_workbook `
  "exel\Credit Fournisseurs 2026.xls" `
  --output "$env:TEMP\credit-fournisseurs-supplier-scope.json"
```

ويمكن إنشاء CSV للمراجعة:

```powershell
python -m scripts.maintenance.analyze_supplier_workbook `
  "exel\Credit Fournisseurs 2026.xls" `
  --format csv `
  --output "$env:TEMP\credit-fournisseurs-supplier-scope.csv"
```

لا ينبغي إضافة report ناتج عن ملف العمل الحقيقي إلى git، لأن أسماء الأوراق
قد تحمل معلومات تشغيلية. اختبارات المشروع تستخدم workbook double صغيرا
ومجهولا فقط.

## محتوى التقرير وقواعد التصنيف

يحتوي التقرير لكل ورقة على الاسم وعدد الصفوف والأعمدة والمقاطع المكتشفة
وعدد الصفوف الرقمية المرشحة ومجاميع `Poids` و`Montant` الظاهرة رقميا.
لا يحتفظ التقرير بصفوف المصدر أو محتوى `Obs` أو أرقام الهاتف.

| التصنيف | القاعدة |
| --- | --- |
| `OUT_OF_SCOPE` | اسم ورقة معروف بأنه ليس دفتر مورد، حتى إن بدا قالب أعمدته مشابها |
| `SUPPLIER_CANDIDATE` | مقطع يحمل `Date` و`Poids` و`Afaçon` أو `Montant` مع صفوف رقمية، أو مقطعان معلّمان بوضوح `LOCAL` و`IMPORT` |
| `NEEDS_MAPPING` | قالب ناقص، أو أكثر من مقطع أفقي بلا mapping صريح، أو ورقة غير مؤكدة، أو القالب الخاص `Ballo`/`Badi` |

المجاميع لا تحاول تفسير نصوص الأرقام أو الوحدات النصية؛ تحسب الخلايا
الرقمية typed فقط حتى لا ينتج فرق مالي أو وزني عن تخمين تنسيق قديم.
كما تستبعد صفوف الإجماليات التي تحمل مؤشرات مثل `TOTAL` أو `SOLDE`.

## نتيجة baseline غير الحساسة

شغل المحلل قراءة فقط على ملف المصدر في **2026-05-26** دون كتابة report
إلى المستودع ودون اتصال بقاعدة البيانات. قرأ `41` ورقة وكانت خلاصة
التصنيف:

| التصنيف | العدد |
| --- | ---: |
| `SUPPLIER_CANDIDATE` | 24 |
| `OUT_OF_SCOPE` | 8 |
| `NEEDS_MAPPING` | 9 |

هذه الأعداد تحقق baseline أوليا فقط؛ أوراق `NEEDS_MAPPING` وقرار ربط
المرشحين بالموردين لا يزالان بحاجة إلى مراجعة قبل أي مرحلة staging.

## الوضع بعد مراحل دفتر المورد

- يوجد staging ومراجعة mapping وحماية checksum لدفعات المصدر، مع بقاء
  أوراق `OUT_OF_SCOPE` خارج قيود المورد.
- يوجد سند مورد منظم وحسابات `LOCAL/IMPORT` وتسويات مرتبطة بالخزنة
  واستلام اختياري من المخزون ضمن معاملات ذرية.
- يمكن نشر batch مراجع إلى سندات تشغيلية بعد تقرير reconciliation وبأحد
  نمطي `HISTORICAL_ROWS` أو `OPENING_BALANCE`، مع tolerances وoverride موثق.
- توفر شاشة المورد كشف حساب بفترة/حساب وتصدير `XLSX` يعرض
  `Date / Poids / Afaçon / Montant / Obs` مع العيار والرصيد والمصدر
  بصورة أوضح، كما توفر تقرير ديون حسب الحساب ومكافئ الذهب `750‰`
  وتصدير نتيجة مطابقة batch.

يبقى التقرير baseline أداة نطاق أولي، ولا يعد بمفرده إذنا بنشر أي ورقة
دون mapping واعتماد reconciliation من المستخدم المخول.

# Prompts تغطية Excel بالكامل

هذه الوثيقة تصف ما يجب أن يصبح موجودا في GoldShop حتى يكون بديلا كاملا
ومدققا لملفات Excel الموجودة في `exel/`. الغرض منها ليس تنفيذ النقل
مباشرة، بل إعطاء prompts تفصيلية ومتسلسلة لوكيل برمجي أو مطور حتى يضيف
النواقص بطريقة آمنة، قابلة للاختبار، ولا تضيع أثرا ماليا أو معدنيا.

## الهدف النهائي

يعتبر GoldShop مكتملا مقابل ملفات Excel عندما تتحقق الشروط الآتية كلها:

1. كل عملية يومية جديدة تسجل من داخل البرنامج فقط، ولا يحتاج المستخدم
   إلى فتح Excel لإدخال حركة جديدة.
2. كل ملف Excel قديم له واحد من قرارين موثقين:
   - مستورد ومطابق داخل قاعدة البيانات.
   - أو مستبعد من التشغيل بسبب واضح وموقع، مع بقائه أرشيفا للقراءة فقط.
3. كل رصيد مهم في Excel له تقرير مكافئ في البرنامج، مع إمكانية تصديره
   للمراجعة.
4. كل نقل تاريخي يمر عبر staging وmapping وreconciliation قبل الاعتماد.
5. لا توجد ورقة أو عمود أو صيغة تؤثر على المال أو الذهب ولم يتم تمثيلها
   في النظام أو توثيق استبعادها.
6. كل تعديل أو تصحيح أو حذف لحركة مالية/معدنية يتم عبر reversal أو
   correction مدقق، وليس عبر حذف صامت.
7. توجد اختبارات تغطي الاستيراد، المطابقة، الفشل والـ rollback، الصلاحيات،
   والتقارير البديلة.

## ملفات Excel داخل النطاق

| الملف | الدور المتوقع في النظام الجديد | الحالة المطلوبة |
| --- | --- | --- |
| `Credit Fournisseurs 2026.xls` | دفتر الموردين، الحسابات الفرعية، الذهب، الأجرة، التسويات | مغطى جزئيا بمسار الموردين الحالي، ويحتاج cutover فعلي ومطابقة |
| `Credit Client 2026.xls` | ديون العملاء القديمة وحالات السداد الجزئي | يحتاج importer ومطابقة مع `Clients`, `Sales`, `ClientPayments` |
| `Vérssement 2026.xls` | دفعات العملاء القديمة وVRS والحركات المرتبطة بالفواتير | يحتاج importer ومطابقة أرقام الوثائق والرصيد المتاح |
| `Rèparation 2026.xlsx` | الإصلاحات والحرفيون والتسليم والكلفة والفرق | يحتاج importer ومسار مطابقة مع `Repairs` والحرفيين |
| `inventaire 2026.xlsx` | رصيد مخزون افتتاحي حسب المواقع والفئات والوزن | يحتاج stock baseline/reconciliation وربط بالفئات والمواقع |
| `HLM 2026.xlsx` | لوحة شهرية للمدخول، الوزن، TPE، العملات، الصناديق، المصاريف | يحتاج dashboard شهري وتقارير مالية بديلة |
| `PA Facture 2026.xlsx` | مشتريات/فواتير PA ومجاميع وزن ومبلغ شهرية | يحتاج ledger أو تقرير مشتريات مرتبط بالمخزون/الموردين |
| `Ps 2026.xls` | فرق achat/vente وPS/PA ومجاميع شهرية | يحتاج تقرير وزن/فرق شهري واضح ومطابق |
| `Zaket 2025.xlsx` | زكاة/صدقة وحركات دفع ورصيد متبق | يحتاج دفتر زكاة مستقل أو ربط مضبوط بالمصاريف |

## قواعد إلزامية لكل prompts

ألحق هذه القواعد في بداية كل مهمة تنفيذية:

```text
أنت تعمل داخل مشروع GoldShop. النطاق هو جعل البرنامج بديلا كاملا لملفات
Excel الموجودة في exel/ دون إدخال بيانات شخصية أو صفوف Excel الخام في git.

قواعد العمل:
- افحص الكود والاختبارات والوثائق قبل التعديل.
- استعمل أنماط المشروع الحالية: PySide6، MySQL، unittest، managers/services.
- لا تضع ملفات Excel الحقيقية أو تقارير تحتوي أسماء/هواتف/صفوف خام داخل git.
- استعمل fixtures مصغرة ومجهولة فقط.
- لا تنقل بيانات إنتاجية أو تنشر batch فعلي دون backup وrestore مجرب.
- لا تعتمد التخمين في mapping المالي أو المعدني. عند الشك اجعل الحالة NEEDS_REVIEW.
- كل importer يجب أن يكون staged قبل publish.
- كل publish يجب أن يكون داخل transaction واحدة مع rollback كامل عند الفشل.
- كل حركة مال/ذهب يجب أن تسجل المستخدم والصلاحية والسبب والمرجع.
- لا تحذف حركة منشورة لتصحيح خطأ. استعمل reversal/correction موثق.
- حافظ على التوافق مع البيانات القديمة.
- أضف أو حدث الوثائق والاختبارات مع كل تغيير.
- شغل الاختبارات المستهدفة، ثم الاختبارات الأوسع إن كان ذلك ممكنا.
- أنشئ commit وصفي واحد لكل مرحلة فقط.
```

## خريطة الاكتمال المطلوبة

قبل تنفيذ أي prompt، يجب إنتاج gap matrix بهذه الأعمدة:

| الحقل | المعنى |
| --- | --- |
| `excel_file` | اسم ملف Excel |
| `sheet_name` | اسم الورقة دون نشر بيانات حساسة |
| `classification` | `SUPPORTED`, `NEEDS_FEATURE`, `NEEDS_MAPPING`, `OUT_OF_SCOPE` |
| `business_domain` | عميل، مورد، إصلاح، مخزون، مالية، زكاة، TPE، عام |
| `target_tables` | الجداول أو الخدمات التي ستمثل البيانات |
| `required_ui` | الشاشة أو التقرير المطلوب |
| `migration_mode` | كل الحركات، رصيد افتتاحي، أو أرشفة فقط |
| `reconciliation_rule` | كيف يتم إثبات المطابقة |
| `owner_decision_needed` | قرار يدوي مطلوب من مالك العمل |

لا يعتبر النظام مكتملا حتى تصبح كل الأسطر إما `SUPPORTED` أو `OUT_OF_SCOPE`
بسبب واضح.

## Prompt جامع

```text
طبق خطة جعل GoldShop بديلا كاملا لجميع ملفات Excel في exel/.

اقرأ أولا:
- docs/workflows/01-excel-complete-replacement-prompts.md
- docs/official/01-user-guide.md
- docs/official/08-data-model.md
- docs/official/09-development-and-testing.md
- docs/official/10-production-readiness.md
- docs/workflows/07-credit-fournisseurs-supplier-implementation-prompts.md
- docs/workflows/08-supplier-legacy-import-cutover-runbook.md

نفذ المراحل X-00 إلى X-13 بالترتيب. كل مرحلة يجب أن تنتهي بتعديل محدود،
اختبارات مناسبة، تحديث توثيق عند الحاجة، وcommit واحد. لا تنتقل إلى
المرحلة التالية إذا بقي قرار تجاري غير مؤكد، مثل mapping ورقة غامضة أو
طريقة نقل تاريخية قد تغير الأرصدة.

لا تضع بيانات Excel الحقيقية في git. لا تعتمد على اسم ورقة وحده لإنشاء
قيد مالي. كل مال أو ذهب يجب أن يكون قابلا للمطابقة والرجوع audit.
```

## `X-00` - جرد Excel وGap Matrix

```text
المهمة:
ابن أداة جرد read-only لكل ملفات Excel داخل exel/، وأنتج gap matrix
مجهولة لا تحتوي صفوفا خاما أو أرقام هواتف أو أسماء عملاء كاملة.

نفذ الآتي:
1. اقرأ كل ملف `.xls` و`.xlsx` في exel/.
2. استخرج لكل ورقة:
   - عدد الصفوف والأعمدة والخلايا غير الفارغة.
   - أول عناوين أعمدة مفهومة.
   - وجود صيغ وعددها.
   - التصنيف التجاري المقترح.
   - هل الورقة تبدو قابلة للاستيراد أم تحتاج mapping.
3. اربط كل تصنيف بجزء من النظام:
   - Clients / Sales / ClientPayments
   - Suppliers / SupplierOperations
   - Repairs
   - Inventory
   - Expenses / MoneyTransactions / Treasury
   - Reports / Dashboard
4. لا تحفظ أسماء الأشخاص أو نصوص `Obs` الخام في report داخل git.
5. أضف وثيقة gap matrix أو قالبها داخل docs.

معايير القبول:
- يمكن تشغيل أمر واحد ينتج تقرير JSON/CSV خارج git.
- كل ملف Excel يظهر في summary.
- لا توجد بيانات شخصية في fixtures أو commit.
- الاختبارات تثبت تصنيف عينة مجهولة.

الاختبارات:
- unit tests لأداة الجرد.
- اختبار أن التقرير لا يخرج حقول PII خام.

الـ commit المقترح:
feat(excel): add full workbook gap analysis
```

## `X-01` - إطار استيراد Legacy موحد

```text
المهمة:
صمم إطارا موحدا لاستيراد ملفات Excel القديمة، بدلا من بناء importer منفصل
وعشوائي لكل ملف.

نفذ الآتي:
1. أضف أو عمم جداول/خدمات legacy import:
   - LegacyImportSources
   - LegacyImportBatches
   - LegacyImportRows
   - LegacyImportMappings
   - LegacyReconciliationReports
2. اجعل كل مصدر يحمل:
   - اسم الملف.
   - checksum.
   - نوع الدفتر.
   - المستخدم.
   - حالة batch.
   - publication mode.
3. وفر حالات موحدة:
   - ANALYZED
   - STAGED
   - NEEDS_MAPPING
   - READY
   - PUBLISHED
   - REJECTED
   - ARCHIVED_ONLY
4. وفر خدمة عامة:
   - analyze_workbook()
   - stage_rows()
   - update_mapping()
   - validate_batch()
   - publish_batch()
   - export_reconciliation()
5. اجعل publish قابلا للتخصيص حسب domain، لكن audit وchecksum وidempotency
   مشتركة.
6. أضف شاشة أو flow إداري عام يعرض batches القديمة وحالتها.

معايير القبول:
- الموردون الحاليون يمكنهم الاستمرار باستعمال المسار الموجود أو adapter
  فوق الإطار الجديد.
- لا يمكن نشر batch مرتين.
- إعادة رفع نفس الملف لا تضاعف staging دون تأكيد واضح.
- كل batch له reconciliation report.

الاختبارات:
- checksum/idempotency.
- rollback عند فشل publish.
- permission guard للاستيراد والنشر.

الـ commit المقترح:
feat(excel): add unified legacy import framework
```

## `X-02` - ديون العملاء من `Credit Client`

```text
المهمة:
اجعل البرنامج قادرا على تمثيل ملف Credit Client بالكامل: العميل، التاريخ،
الوصف، الوزن، المبلغ، المدفوع، الباقي، والملاحظة.

نفذ الآتي:
1. حلل قالب `Credit Client 2026.xls` دون حفظ الصفوف الخام في git.
2. صمم mapping إلى:
   - Clients
   - Sales أو LegacyClientDebts حسب القرار التصميمي.
   - ClientPayments
   - ClientWalletTransactions عند وجود رصيد.
3. وفر خيارين للنقل:
   - HISTORICAL_ROWS: نقل كل حركة كدين/دفعة تاريخية.
   - OPENING_BALANCE: إنشاء رصيد افتتاحي موثق مع حفظ المصدر في staging.
4. احفظ القيم الأصلية الغامضة كنص source في staging فقط، لا في commit.
5. لا تخلط الوزن المدفوع والمبلغ النقدي دون نوع واضح.
6. وفر شاشة مراجعة:
   - العملاء المقترحون.
   - الأسطر الغامضة.
   - الفروق بين montant/versement/reste.
7. وفر report يثبت:
   - إجمالي الدين النقدي.
   - إجمالي الوزن المتبقي إن وجد.
   - عدد العملاء والأسطر.

معايير القبول:
- لا ينشأ عميل مكرر بسبب اختلاف بسيط في الاسم دون مراجعة.
- أي قيمة مثل "مبلغ + وزن" تبقى NEEDS_REVIEW إن لم يمكن فصلها.
- الرصيد النهائي لكل عميل يطابق Excel أو يظهر الفرق بوضوح.

الاختبارات:
- عميل بدين كامل.
- عميل بسداد جزئي.
- صف يحتوي وزن ومبلغ مختلط يبقى NEEDS_REVIEW.
- publish يفشل ويرجع كل شيء عند خطأ في منتصف النقل.

الـ commit المقترح:
feat(clients): stage and reconcile legacy client credits
```

## `X-03` - دفعات العملاء وVRS من `Vérssement`

```text
المهمة:
غط ملف Vérssement القديم بحيث تصبح الدفعات وأرقام VRS والرصيد المتاح
موجودة داخل نظام ClientPayments/VersementOperations.

نفذ الآتي:
1. حلل القالب والأعمدة:
   - NO
   - Nom
   - Dates
   - Objets
   - Poids
   - Prix
   - Vers
   - Reste
   - Observation
2. صمم mapping إلى:
   - VersementOperations.operation_number
   - ClientPayments
   - Sales عند وجود فاتورة مرتبطة.
   - ClientWalletTransactions عند وجود رصيد حر.
3. دعم الدفعات المركبة:
   - نقد.
   - وزن ذهب.
   - ملاحظة مختلطة تحتاج مراجعة.
4. وفر reconciliation:
   - مجموع versements.
   - مجموع reste.
   - الرصيد المتاح لكل عميل.
   - عدد العمليات حسب السنة.
5. وفر شاشة بحث بنفس احتياجات Excel:
   - بالعميل.
   - رقم VRS.
   - رقم فاتورة.
   - حالة مستهلك/متاح/جزئي.

معايير القبول:
- لا يضيع رقم VRS القديم.
- لا تستعمل `ClientPayments.id` بديلا عن رقم الوثيقة القديم دون حفظ المرجع.
- الدفعات المرتبطة بفواتير لا تصبح رصيدا حرا بالخطأ.
- أي تحويل وزن إلى مبلغ يحتاج سعر/عيار واضح أو يبقى NEEDS_REVIEW.

الاختبارات:
- VRS حر.
- VRS مرتبط ببيع.
- VRS جزئي الاستهلاك.
- تكرار رقم قديم يرفض أو يطلب mapping.

الـ commit المقترح:
feat(payments): import and reconcile legacy versements
```

## `X-04` - الإصلاحات والحرفيون من `Rèparation`

```text
المهمة:
اجعل نظام الإصلاحات يغطي أوراق Rèparation بالكامل: الرقم، العميل، الهاتف،
تاريخ الاستلام، الشيء، الوزن، تاريخ رجوعه من الحرفي، تاريخ الخروج، السعر،
البيع، والفرق.

نفذ الآتي:
1. حلل كل ورقة كحرفي أو ورشة.
2. صمم mapping إلى:
   - Repairs
   - Suppliers حيث supplier_type = ARTISAN أو BOTH
   - Client records عند الحاجة دون تكرار مفرط.
3. أضف حقولا ناقصة إذا لزم:
   - legacy_repair_number
   - artisan_cost
   - customer_price
   - margin_difference
   - received_from_artisan_date
   - delivered_to_client_date
   - legacy_source_reference
4. وفر حالات واضحة:
   - Received
   - SentToArtisan
   - Ready
   - Delivered
   - Cancelled/Archived عند الحاجة.
5. وفر importer:
   - كل ورقة إلى حرفي.
   - الأسطر ذات "x" أو تواريخ غامضة تبقى NEEDS_REVIEW.
6. وفر تقرير مطابقة:
   - عدد الإصلاحات لكل حرفي.
   - مجموع كلفة الحرفي.
   - مجموع سعر العميل.
   - مجموع الفرق.

معايير القبول:
- يمكن استعمال شاشة الإصلاحات بدلا من الورقة اليومية.
- لا تتحول الأسطر الفارغة أو المجاميع إلى إصلاحات.
- التواريخ الغامضة لا تنشر دون مراجعة.

الاختبارات:
- إصلاح مكتمل.
- إصلاح عند الحرفي.
- إصلاح بلا وزن.
- صف summary بصيغ Excel لا ينشر.

الـ commit المقترح:
feat(repairs): import and reconcile legacy repair workbooks
```

## `X-05` - المخزون الافتتاحي من `inventaire`

```text
المهمة:
اجعل البرنامج قادرا على مطابقة inventaire القديم، سواء بنقل قطع مفصلة
أو بإنشاء رصيد افتتاحي حسب الفئة والموقع.

نفذ الآتي:
1. حلل أعمدة المخزون كفئات/مواقع.
2. قرر مع مالك العمل طريقة النقل:
   - لا توجد تفاصيل قطع: OpeningStockSummary.
   - توجد تفاصيل كافية: Inventory items.
3. أضف بنية إن لم تكن موجودة:
   - StockOpeningBatches
   - StockOpeningLines
   - category/location/weight/purity/source_reference
4. اربط بالأقسام الحالية:
   - Categories
   - ProductNames
   - StorageLocations
   - Inventory
5. وفر reconciliation:
   - وزن كل فئة.
   - وزن كل موقع.
   - الوزن الإجمالي.
   - فرق البرنامج مقابل Excel.

معايير القبول:
- يمكن إثبات الرصيد الافتتاحي للمخزون بتاريخ قطع.
- لا تنشأ منتجات للبيع إن كانت البيانات مجرد مجموعات لا قطع فعلية.
- لا يختلط مخزون الواجهة مع أمانات أو versements أو أحجار.

الاختبارات:
- opening summary فقط.
- إنشاء منتجات فعلية عند وجود تفاصيل كافية.
- رفض mapping لفئة غير معروفة دون قرار.

الـ commit المقترح:
feat(inventory): add legacy inventory opening reconciliation
```

## `X-06` - بديل `HLM` الشهري

```text
المهمة:
ابن تقارير ولوحة شهرية تغطي منطق HLM: recettes، أوزان PS/OC، TPE،
Euro، أشخاص/صناديق، magasin/maison، sadaka/zakat، ومجاميع شهرية.

نفذ الآتي:
1. حلل الورقة دون نقل نصوص شخصية.
2. عرف metrics المطلوبة:
   - daily revenue.
   - sold weight.
   - scrap/old gold weight.
   - TPE amount.
   - currency movements.
   - store cash and safe state.
   - monthly expenses by category.
   - employee/person-related movements إن كانت تشغيلية.
3. اربط كل metric بمصدره في البرنامج:
   - Sales
   - SaleItems
   - MoneyTransactions
   - TreasuryMetals
   - Expenses
   - RegisterSessions
4. أضف missing domain فقط إذا لم يكن موجودا:
   - MonthlyManagementLedger
   - ManualAdjustmentJournal
5. وفر شاشة Reports:
   - اختيار شهر.
   - daily table.
   - monthly recap.
   - export XLSX/PDF.
6. وفر reconciliation مع HLM:
   - مقارنة المجاميع الشهرية.
   - إبراز الفروق.
   - notes لكل فرق مقبول.

معايير القبول:
- يمكن لصاحب المتجر رؤية نفس مؤشرات HLM داخل البرنامج.
- لا تعتمد التقارير على إدخال يدوي مكرر لما يسجله POS والخزنة.
- أي metric لا يملك مصدر بيانات واضح يضاف له journal مضبوط ومصرح.

الاختبارات:
- شهر كامل مصغر.
- يوم بلا مبيعات.
- TPE وحركة نقدية في نفس اليوم.
- export monthly recap.

الـ commit المقترح:
feat(reports): add monthly management dashboard replacing HLM workbook
```

## `X-07` - PA/PS وفرق Achat/Vente

```text
المهمة:
غط ملفات `PA Facture` و`Ps` عبر تقارير وزن ومبلغ شهرية تربط المشتريات
والمبيعات والمخزون والموردين.

نفذ الآتي:
1. عرف معنى PA وPS في سياق المتجر بقرار موثق من مالك العمل.
2. اربط PA بمصادر:
   - supplier receipts.
   - inventory purchase cost.
   - purchase invoices إن وجدت.
3. اربط PS بمصادر:
   - Sales.
   - SaleItems.
   - sold weights.
4. أضف تقرير:
   - Achat weight.
   - Vente weight.
   - Difference.
   - amount HT إن كان مطلوبا.
   - monthly totals.
5. إذا كان ملف PA يمثل فواتير خارجية لا توجد في النظام، أضف:
   - PurchaseInvoices
   - PurchaseInvoiceLines
   - supplier link optional.
6. وفر reconciliation مقابل Excel.

معايير القبول:
- يمكن استخراج نفس مجاميع الشهر دون حساب يدوي في Excel.
- الفرق بين achat/vente محسوب من بيانات تشغيلية أو من journal واضح.
- لا تستخدم supplier debt كفاتورة PA إلا إذا كان القرار المحاسبي موثقا.

الاختبارات:
- شهر فيه مشتريات ومبيعات.
- شهر فيه مشتريات فقط.
- فرق وزن سالب/موجب.
- export report.

الـ commit المقترح:
feat(reports): add PA PS purchase sale weight reconciliation
```

## `X-08` - زكاة وصدقة من `Zaket`

```text
المهمة:
اجعل الزكاة والصدقة دفترا واضحا لا يضيع داخل مصاريف عامة فقط.

نفذ الآتي:
1. قرر إن كان `Zaket` سيبقى ExpenseCategory فقط أو يحتاج ledger مستقل.
2. إن كان ledger مستقل مطلوبا، أضف:
   - ZakatFunds
   - ZakatTransactions
   - beneficiary/notes/payment_date/amount/source_reference
3. اربط الصرف بحركة خزنة MoneyTransactions.
4. وفر حالات:
   - ALLOCATED
   - PAID
   - CORRECTED
5. وفر report:
   - الرصيد الافتتاحي.
   - المدفوعات.
   - المتبقي.
   - تصدير سنوي.
6. وفر importer من `Zaket 2025.xlsx` مع staging ومراجعة.

معايير القبول:
- يمكن معرفة كم بقي من الزكاة دون Excel.
- كل دفع زكاة له أثر صندوق أو سبب واضح إذا كان تاريخيا.
- لا تختلط الزكاة بمصاريف تشغيلية عادية في التقارير.

الاختبارات:
- allocation أولي.
- دفع جزئي.
- تصحيح دفع.
- تقرير سنة.

الـ commit المقترح:
feat(finance): add zakat ledger and legacy import
```

## `X-09` - TPE وOR Casse وBONO والدفاتر الخاصة

```text
المهمة:
لا تترك الأوراق الخاصة خارج النظام بلا قرار. صنف TPE وOR Casse وBONO
والدفاتر العامة إما كmodules واضحة أو كأرشيف مستبعد بتوقيع.

نفذ الآتي:
1. لكل دفتر خاص، حدد القرار:
   - TPE: payment method / card settlement ledger.
   - OR Casse: scrap gold ledger / treasury metals / refining.
   - BONO: merchandise/special ledger.
   - General assets: archive only أو finance ledger.
2. إذا كان TPE مطلوبا:
   - أضف payment_method = TPE في المبيعات والدفعات.
   - أضف تقرير تسوية TPE حسب التاريخ والبطاقة إن لزم.
3. إذا كان OR Casse مطلوبا:
   - أضف ScrapGoldLedger أو اربطه بـ TreasuryMetals.
   - وفر tracking للوزن، العيار، التحويل، الفقد، والبيع/الاستهلاك.
4. إذا كان BONO مطلوبا:
   - قرر هل هو مخزون، مورد، أو دفتر خاص.
   - لا تنشره كمورد دون قرار.
5. لكل دفتر مستبعد:
   - احفظ classification = ARCHIVED_ONLY.
   - احفظ السبب.
   - وفر تقرير نطاق دون بيانات خام.

معايير القبول:
- لا توجد ورقة معروفة خارج نطاق الموردين ولكنها مؤثرة ماليا بلا قرار.
- TPE إن كان مستخدما يصبح payment method قابل للتقرير.
- OR Casse إن كان مستخدما لا يختلط بمخزون البيع العادي.

الاختبارات:
- TPE payment في بيع وتقرير يومي.
- scrap movement.
- archived-only sheet لا تنشر قيودا.

الـ commit المقترح:
feat(finance): classify special legacy ledgers for replacement
```

## `X-10` - التقارير والتصدير البديل

```text
المهمة:
وفر بدائل مرئية ومصدرة لكل جدول كان Excel يعطيه للمالك.

نفذ الآتي:
1. أضف report catalog يغطي:
   - ديون العملاء.
   - الدفعات/VRS.
   - الموردون والحسابات.
   - الإصلاحات.
   - المخزون.
   - HLM الشهري.
   - PA/PS.
   - Zakat.
   - TPE/Scrap إن اعتمدت.
2. لكل تقرير:
   - filters.
   - totals.
   - export XLSX.
   - export PDF عند الحاجة.
   - timestamp واسم المستخدم.
3. اجعل التقارير تقرأ من قاعدة البيانات فقط، لا من Excel.
4. أضف مقارنة legacy reconciliation عند وجود batch منشور.

معايير القبول:
- يستطيع المستخدم طباعة/تصدير كل تقرير كان يحتاجه من Excel.
- أسماء التقارير مفهومة لصاحب العمل.
- export لا يكشف أسرارا تقنية أو tokens.

الاختبارات:
- كل تقرير يولد بيانات وتصدير في fixture.
- الصلاحيات تمنع تقريرا حساسا.

الـ commit المقترح:
feat(reports): add complete Excel replacement report catalog
```

## `X-11` - الصلاحيات والتدقيق

```text
المهمة:
أغلق كل مسار حساس مرتبط باستبدال Excel بصلاحيات وتدقيق.

نفذ الآتي:
1. أضف صلاحيات منفصلة:
   - legacy_import_analyze
   - legacy_import_stage
   - legacy_import_map
   - legacy_import_publish
   - legacy_import_override
   - legacy_import_archive
   - legacy_report_export
2. أضف صلاحيات domain-specific عند الحاجة:
   - client_credit_import
   - versement_import
   - repair_import
   - inventory_opening_publish
   - management_report_view
   - zakat_manage
   - scrap_manage
3. تحقق من الصلاحية في الخدمة وليس الواجهة فقط.
4. سجل SystemLogs لكل:
   - analyze.
   - stage.
   - mapping.
   - publish.
   - override.
   - reversal.
   - export حساس.
5. أضف سبب إلزامي لكل override فوق tolerance.

معايير القبول:
- مستخدم بلا صلاحية لا يستطيع النشر حتى لو استدعى service مباشرة.
- audit يذكر المستخدم والوقت والbatch والسبب.
- لا توجد user_id ثابتة في مسارات الاستيراد.

الاختبارات:
- authorized/unauthorized لكل عملية.
- UI hide/disable.
- direct service rejection.

الـ commit المقترح:
feat(permissions): audit and guard full legacy replacement workflows
```

## `X-12` - Runbook النقل والقطع عن Excel

```text
المهمة:
اكتب runbook تشغيلي كامل لنقل كل ملفات Excel، وليس الموردين فقط.

يجب أن يحتوي runbook:
1. تجميد ملفات Excel.
2. حساب checksum لكل ملف.
3. backup كامل لقاعدة البيانات.
4. restore تجريبي على قاعدة اختبار.
5. تشغيل analyze لكل ملف.
6. مراجعة gap matrix.
7. تنفيذ staging لكل domain.
8. mapping يدوي حيث يلزم.
9. reconciliation لكل ملف.
10. publish على قاعدة اختبار.
11. UAT مع مالك العمل.
12. publish على الإنتاج.
13. فترة تشغيل متواز.
14. قرار جعل Excel read-only.
15. خطة rollback.

معايير القبول:
- يمكن لشخص غير المطور اتباع الوثيقة خطوة بخطوة.
- كل خطوة لها مخرج واضح: ملف تقرير، checksum، توقيع، أو نتيجة اختبار.
- لا يوجد أمر قد يكتب في الإنتاج دون تحذير صريح.

الـ commit المقترح:
docs(excel): add full cutover runbook
```

## `X-13` - قبول شامل واختبارات نهائية

```text
المهمة:
أثبت أن GoldShop أصبح يغطي Excel بالكامل عبر اختبارات ووثائق قبول.

نفذ الآتي:
1. أضف fixtures مجهولة لكل domain:
   - client credit.
   - versement.
   - supplier.
   - repair.
   - inventory opening.
   - monthly management.
   - PA/PS.
   - zakat.
   - TPE/scrap إن اعتمدت.
2. أضف اختبار workflow:
   analyze -> stage -> map -> validate -> publish -> reconcile -> report/export.
3. أضف failure injection:
   - فشل في منتصف publish.
   - batch مكرر.
   - mapping ناقص.
   - فرق فوق tolerance.
   - مستخدم بلا صلاحية.
4. شغل:
   - اختبارات domain.
   - اختبارات database.
   - اختبارات reports.
   - اختبارات permissions.
   - full unittest إن كان ممكنا.
5. حدث `docs/official/10-production-readiness.md` بقرار الحالة.

معايير الإعلان:
- كل ملف Excel له status نهائي.
- كل report legacy له بديل في البرنامج.
- كل رصيد مطابق أو له فرق مقبول بسبب موثق.
- كل Excel أصبح read-only أو archived.

الـ commit المقترح:
test(excel): verify complete legacy workbook replacement
```

## قرارات تجارية لا يستطيع الكود اتخاذها وحده

| القرار | لماذا يلزم |
| --- | --- |
| هل يتم نقل التاريخ كسطور كاملة أو كرصيد افتتاحي | يؤثر على عدد القيود والتقارير |
| معنى PA وPS بدقة | يحدد الربط بين الموردين والمخزون والمبيعات |
| هل HLM يمثل تقريرا فقط أم دفتر إدخال مستقل | يحدد هل نحتاج جداول جديدة |
| هل TPE مجرد طريقة دفع أم دفتر تسوية مستقل | يؤثر على cash reconciliation |
| هل OR Casse مخزون كسر أم خزنة معدن مستقلة | يؤثر على الوزن والعيار والفقد |
| طريقة دمج أسماء العملاء القديمة | تمنع تكرار العملاء |
| طريقة دمج أسماء الحرفيين والموردين | تمنع تكرار الشركاء |
| tolerances المقبولة للوزن والمال | تمنع نشر فروق غير مقبولة |

إذا لم تكن هذه القرارات مكتوبة، يجب أن يتوقف التنفيذ عند `NEEDS_MAPPING`
أو `NEEDS_OWNER_DECISION` بدلا من إنشاء قيود مالية بتخمين.

## تعريف الاكتمال العملي

في نهاية هذه الخطة يجب أن يستطيع مالك المتجر الإجابة عن الأسئلة الآتية
من داخل GoldShop دون فتح Excel:

- من يدين لنا وكم بقي عليه نقدا أو ذهبا؟
- لمن ندين من الموردين، وبأي حساب وعيار؟
- ما الدفعات المتاحة والمستهلكة ورقم كل VRS؟
- ما حالة كل إصلاح وعند أي حرفي؟
- ما رصيد المخزون الافتتاحي والحالي حسب الفئة والموقع؟
- ما مداخيل الشهر ومصاريفه وTPE والعملات والفروق؟
- ما وزن الشراء والبيع والفرق الشهري؟
- كم خصص ودفع وبقي من الزكاة؟
- ما الدفاتر القديمة التي نقلت، وما التي أرشفت فقط، ومن وافق؟

إذا بقي سؤال من هذه الأسئلة يحتاج Excel للإجابة عنه، فالبرنامج لم يكتمل
بعد مقابل Excel.

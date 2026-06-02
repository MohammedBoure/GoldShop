# نموذج البيانات

ينشئ `database/base/schema_initializer.py` الجداول والـ views والفهارس
المعرّفة في `database/base/tables.py` و`database/base/views_indexes.py`.
يخزن `AppMetadata` بصمة المخطط لمنع إعادة تنفيذ كل خطوات التهيئة دون حاجة.

## البيانات المرجعية

| الجدول | الوظيفة |
| --- | --- |
| `Users` | المستخدم، hash كلمة المرور، الدور والصلاحيات JSON |
| `MetalTypes` | المعدن، العيار `purity_value` ونوعه ذهب/فضة |
| `Categories` | تصنيفات المنتجات واسم العرض في الفاتورة |
| `ProductNames` | تسميات المنتجات المتكررة |
| `StorageLocations` | مواقع المخزون |
| `Currencies` | العملات/المعادن وأسعار التحويل، ومنها `DZD`, `OR`, `ARG` |
| `TreasuryLocations` | خزنة `SAFE` أو صندوق `REGISTER` |
| `ExpenseCategories` | تصنيفات المصروفات |
| `InvoiceNotes` | نصوص جاهزة على الفواتير |

## العملاء والموردون

| الجدول | الوظيفة |
| --- | --- |
| `Clients` | بيانات العملاء؛ السجل `id=1` هو عميل البيع العابر الافتراضي |
| `Suppliers` | المورد أو الحرفي ونوعه وعياره الأساس |
| `PartnerInitialBalances` | الأرصدة الافتتاحية بعملة أو معدن |
| `SupplierTransactions` | حركات المورد النقدية والمعدنية والتسويات |
| `SupplierAccounts` | الحساب الفرعي للمورد، مثل `DEFAULT` أو `LOCAL` أو `IMPORT`، وعياره المرجعي |
| `SupplierOperations` | سند المورد الذي يجمع عملية توريد أو تسوية وحالتها ومصدرها والمستخدم المنشئ |
| `SupplierOperationLines` | سطور السند: الوزن الخام/المحاسبي، الأجرة، المبلغ، فرق المراجعة، المعدن أو العملة ومصدر السطر |
| `LegacyImportBatches` | تحليل ملف `.xls` قديم: اسم الملف، checksum، المستخدم، حالة المراجعة وعدد الأسطر/الأخطاء |
| `LegacyImportRows` | أسطر staging الخام والمطبعة وقرار النطاق وmapping المورد/الحساب المقترح |

### دفتر المورد المنظم

أضيف نموذج سندات المورد بصورة متوافقة مع السجل القديم:

- يحمل `SupplierAccounts` قيد uniqueness على `(supplier_id, code)`، وبذلك
  يمكن للمورد نفسه امتلاك حسابي `LOCAL` و`IMPORT` بعيار مرجعي منفصل.
- يربط `SupplierOperations` سندا واحدا بحساب واحد، ويمكن ربط عدة سطور
  في `SupplierOperationLines` بالسند نفسه.
- يحمل `SupplierTransactions` حقلي `supplier_account_id` و`operation_id`
  بصورة nullable حتى تبقى الحركات القديمة قابلة للقراءة دون إعادة كتابة.
- يحمل `PartnerInitialBalances.supplier_account_id` بصورة nullable لإتاحة
  رصيد افتتاحي لحساب فرعي مستقبلا، بينما تبقى الأرصدة القديمة ضمن
  الحساب التوافقي `DEFAULT`.
- يفصل `fixing_price_per_gram` عن `labor_price_per_gram`: الأول سعر
  تثبيت/تسوية نقدية، والثاني أجرة تصنيع.
- يحسب `SupplierOperationManager` الوزن المحاسبي
  `raw_weight * input_purity / reference_purity` بدقة `0.001 g`، والأجرة
  `raw_weight * labor_price_per_gram` بدقة `0.01 DA`.
- إذا كان `money_amount` المصدر مختلفا عن الأجرة المحسوبة، يبقى المبلغان
  محفوظين ويكتب الفرق في `amount_difference` مع `requires_review`.
- يسجل `money_amount` في هذه المرحلة بالدينار `DZD` فقط؛ لا تنشر الخدمة
  عملة أجنبية قبل إضافة تحويل صريح ومراجعته.
- تنشئ العمليات `POSTED` فقط قيود `SupplierTransactions`. المسودات لا
  تؤثر في الرصيد. لا يعدل أو يحذف قيد منشور أو سطر legacy مباشرة؛
  يصحح السند القابل للعكس بسند `REVERSAL` منشور يحفظ الأصل والسبب.
- ترفض خدمة العكس العام سندا مرتبطا بحركة `MoneyTransactions` أو قطعة
  `TreasuryMetals` أو منتج `Inventory`، لأن تصحيحه يحتاج مسارا ذرياً
  يعكس الأصل المادي أو النقدي معه ولا يجوز أن يعكس الدين وحده.
- يسجل السند `created_by_user_id` عند الإنشاء، و`posted_by_user_id` مع
  `posted_at` عند إنشاء أثر الرصيد، ولا تستخدم الخدمة مستخدما افتراضيا.
- تدعم خدمة التسوية الذرية `CASH_PAYMENT` و`METAL_PAYMENT` و
  `METAL_FIXING_PAYMENT` و`RETURN_TO_SUPPLIER`، وتضع أساس سند
  `REVERSAL`. لا تقبل التسوية المالية من الشاشة دون مستخدم مسجل وموقع
  خزينة فعلي.
- يربط `MoneyTransactions.supplier_operation_id` السحب النقدي بسند
  المورد. يسجل fixing في `fixing_price_per_gram`، ولا يعاد استعمال
  أجرة التصنيع لهذا المعنى.
- في دفع المعدن تقفل الخدمة قطع `TreasuryMetals` المحددة وتتحقق من
  حالتها وموقعها وعملتها، ثم تستهلكها مع قيد المورد ضمن transaction
  واحدة. يحفظ `received_supplier_operation_id` و
  `consumed_by_supplier_operation_id` رابط الأثر العيني بالسند، واختلاف
  العيار يحفظ كسطر `ASSAY_ADJUSTMENT` مرتبط به.
- استلام معدن من المورد عبر شاشة التسوية ينشئ قطعة `TreasuryMetals`
  وقيد الدين في transaction واحدة؛ لا يسمح بالاستلام المعدني الورقي
  دون موقع خزينة.
- توفر شاشة المورد الآن إدارة حسابات `LOCAL` و`IMPORT` وتفعيلها أو
  تعطيلها دون حذف التاريخ، وتعرض أرصدة الحسابات وإجمالي المورد.
- يسجل حوار `Bon d'achat` اليومي سطرا أو عدة سطور من
  `Poids / Afacon / Montant` عبر `post_structured_receipt` فقط. يعرض
  الوزن المحاسبي والمبلغ المحسوب قبل الحفظ، ويحفظ المبلغ المدخل المختلف
  مع علامة المراجعة وفق P-02، مع إضافة المعدن المستلم في الخزنة داخل
  المعاملة نفسها.
- يعرض تاريخ المورد مرجع السند والحساب الفرعي ورصيده التراكمي الأولي.
  تبقى صفوف `LEGACY` قابلة للعرض، بينما لا تعدل صفوف السند المنظم من
  أدوات تحرير السطر القديم.
- تعرض واجهات إدخال المنتج قرارا صريحا للمورد: `Stock uniquement / dette deja enregistree`
  وهو الخيار الافتراضي، أو `Reception fournisseur a credit / creer un bon` مع اختيار
  حساب `LOCAL` أو `IMPORT` فعال.
- ينفذ `post_stocked_goods_receipt` إنشاء منتج `Inventory` وسند `GOODS_RECEIPT`
  وقيود الوزن والأجرة في transaction واحدة، ويحفظ الرابط في
  `SupplierOperationLines.inventory_id`. يمثل المنتج الأصل المادي في هذا المسار،
  لذلك لا تنشأ قطعة `TreasuryMetals` ثانية لنفس البضاعة.
- كل عملية إضافة منتج من النماذج الحالية تنشئ، عند اختيار الاستلام على الحساب،
  سندا ذا سطر واحد مرتبطا بذلك المنتج. تعديل منتج موجود لا ينشئ سند مورد جديدا،
  ولا يحذف النظام منتجا مرتبطا بسند توريد دون تنفيذ عكس مالي موثق لاحقا.
- تحفظ خدمة `LegacySupplierImportManager` ملف المورد القديم في staging للمراجعة
  فقط: يفحص `checksum` لمنع تكرار الرفع، ويحفظ التقرير والأسطر في
  `LegacyImportBatches` و`LegacyImportRows` تحت صلاحية
  `supplier_import_stage`. تقبل الخدمة منح `act_sup_legacy_import` القديم
  مؤقتا للتوافق. إعادة بناء preview لنفس الملف تتطلب تأكيدا صريحا.
- لا تنشر عملية staging وحدها أسطرها إلى `SupplierOperations` أو
  `SupplierTransactions`. تحفظ أوراق `OUT_OF_SCOPE` كقرار نطاق فقط، وتبقى قوالب `Ballo` و`Badi`
  أو الأقسام الغامضة كعلامة `NEEDS_REVIEW` بلا قيم خام حتى يطلب المستخدم
  تضمين الورقة صراحة ثم يحدد mapping.
- تعرض نافذة الاستيراد الإدارية القيم الخام والمطبعة والفروق المحسوبة، وتسمح
  باقتراح مورد/حساب موجود أو جديد للسطر أو للقسم؛ يبقى فرق `Montant`
  `NEEDS_REVIEW` حتى يؤكد المستخدم مراجعته، وإنشاء الرصيد مرحلة لاحقة.
- تقبل مراجعة الصفوف التاريخية الأنواع `GOODS_RECEIPT`, `LABOR_CHARGE`,
  `CASH_PAYMENT`, `METAL_PAYMENT`, `METAL_FIXING_PAYMENT` و
  `RETURN_TO_SUPPLIER`. تطبع الأعمدة الاختيارية `Titre` و`Fixing` إلى
  العيار المدخل وسعر التثبيت؛ ولا تحمل قيمة fixing معنى الأجرة.
- بعد اكتمال mapping، تنشر `LegacySupplierPublishManager` batch واحدا ضمن
  transaction واحدة فقط بعد تقرير مصالحة. يختار المستخدم على مستوى batch
  كله أحد النمطين: `HISTORICAL_ROWS` لإنشاء سند لكل سطر تاريخي، أو
  `OPENING_BALANCE` لإنشاء سند افتتاحي مجمع لكل حساب بتاريخ قطع صريح مع
  إبقاء التفاصيل في staging كأرشيف المصدر.
- يكتب `HISTORICAL_ROWS` أثر دفتر المورد التاريخي للتسويات والمرتجعات،
  بما فيه فرق عيار معلوماتي `ASSAY_ADJUSTMENT`، ولا ينشئ حركة صندوق أو
  استهلاك قطعة خزنة حالية لحدث قديم. أما التسوية التشغيلية الجديدة فتستعمل
  خدمة الخزنة الذرية. لا يقبل `OPENING_BALANCE` حركات تفصيلية لم يراجعها
  المستخدم صراحة كرصيد افتتاحي، كي لا تتحول المشتريات والمدفوعات إلى
  أرصدة موجبة خاطئة.
- يسجل batch المنشور `publication_mode` و`cutoff_date` وتقرير المصالحة
  والمستخدم والوقت، وتحمل أسطر staging رابط `published_operation_id`.
  تحمل سطور السند التشغيلية مرجع `LegacyImportRows:<id>` في النمط
  التفصيلي أو مرجع batch والحساب في النمط المجمع.
- يقارن تقرير الاعتماد عدد الأسطر، الوزن الخام والمحاسبي، صافي أثر الوزن،
  المبلغ والأجرة ومبلغ fixing وصافي أثر الدينار والفروق لكل حساب وللإجمالي.
  حد فرق الوزن `0.001 g` وحد فرق المال
  `0.01 DA`; تجاوزهما يمنع النشر إلا بصلاحية
  `supplier_reconciliation_override` وسبب محفوظ مع batch.
- إذا لم يحمل السطر القديم عيار إدخال مستقلا، يعامل النشر وزن `Poids`
  بوحدة عيار الحساب المراجع، ولا يفترض تحويلا معدنياً غير ظاهر في المصدر.
- إنشاء مورد أو حساب مقترح يحدث داخل transaction النشر وبعد التحقق من
  mapping فقط، مع إعادة استعمال المورد/الحساب الموجودين عند تطابقهما.
  لا تنشر صفوف `OUT_OF_SCOPE`.
- تتحقق طبقة التنفيذ من المستخدم النشط وصلاحيات
  `supplier_operation_create`, `supplier_payment_post`,
  `supplier_statement_view`, `supplier_statement_export`,
  `supplier_import_stage`, `supplier_import_publish`,
  `supplier_reconciliation_override` و`supplier_operation_reverse`.
  تسجل عمليات الإنشاء/النشر/الدفع والعكس ومرحلة الاستيراد والـ override
  في `SystemLogs` بالمستخدم والمرجع والسبب داخل المعاملة المالكة للعملية.
- يبقى `SupplierManager.process_multi_mode_settlement` توافقيا لتدفقات
  الحرفيين فقط عند تمرير `artisan_compatibility=True` مع مستخدم فعلي؛
  ويرفض استخدامه كمنفذ مباشر لتجاوز خدمة سندات المورد.
- تستمر شاشة الحرفيين في استخدام التسوية الذرية للخزنة مع سياق
  `artisan_compatibility=True` وصلاحية `act_artisan_pay`، فلا تفقد
  هوية المنفذ ولا تحتاج صلاحية دفتر المورد.
- توفر `SupplierStatementManager` كشف حساب قراءة فقط بفترة وحساب فرعي
  أو إجمالي المورد. يبدأ برصيد أول المدة، ويعرض سندات
  `SupplierOperations` وسطور `Poids / Afaçon / Montant` ومصدرها وحالتها
  والرصيد الجاري، ثم رصيد آخر المدة. تظهر حركات `SupplierTransactions`
  القديمة غير المرتبطة بسند كوثائق `LEGACY` ضمن حساب `DEFAULT` ولا تختفي.
- يصدر كشف المورد وتقرير ديون الموردين وتقرير مطابقة batch إلى `XLSX`.
  يحسب تقرير الديون الذهب بعيار الحساب كما هو ثم المكافئ المرجعي
  `750‰`، مع عرض الفضة و`DA` منفصلين.

لا تؤثر بيانات Excel في أرصدة المورد إلا بعد اعتماد batch صراحة عبر مسار
النشر المراجع. تعرض قراءة الحركة القديمة دون حساب مرتبط باعتبارها ضمن `DEFAULT` فقط، بينما توفر الخدمة ملخصا منفصلا
لحسابات `LOCAL` و`IMPORT`. يبقى مسار عمليات الخدمة/الأجرة التاريخي
للحرفيين متوافقا، أما شاشة المورد فتستعمل خدمة الخزينة الذرية حصرا.

## المخزون والبيع

### `Inventory`

يمثل القطعة أو الرصيد المخزني:

| الحقل/المجموعة | المعنى |
| --- | --- |
| `item_type` | `WEIGHT` أو `PIECE` |
| `weight`, `remaining_weight` | الوزن الأصلي والمتبقي |
| `quantity`, `remaining_quantity` | الكمية الأصلية والمتبقية |
| `metal_cost_per_gram`, `labor_cost_per_gram` | تكلفة المعدن والمصنعية |
| `selling_price`, `profit_margin`, `margin_type` | التسعير |
| `status` | `Available`, `Sold`, `Partially_Sold`, `Reserved`, `Scrap`, `Repair`, `Lost` |
| `reserved_for_client_id` | العميل المرتبط بجزء غير مسلم |
| `supplier_id` | المورد الموسوم على المنتج؛ لا يعني وجود دين إلا إذا ربط سطر سند به عبر `SupplierOperationLines.inventory_id` |

### `Sales`

رأس الفاتورة:

- العميل والتاريخ والعملة.
- المبلغ الإجمالي والخصم والنهائي والمدفوع.
- `remaining_amount` محسوب في MySQL.
- الوزن المدفوع والمتبقي.
- حالة الدفع: `Paid`, `Partial`, `Unpaid`.

### `SaleItems`

يربط الفاتورة بالمخزون ويحفظ:

- سعر ووزن المنتج المباع.
- التكلفة وسعر المعدن وقت البيع.
- الوزن المدفوع للعنصر.
- هل سلم العنصر وتاريخ التسليم.

## الدفعات والوثائق

### `VersementOperations`

عملية المستند المرئي:

| الحقل | المعنى |
| --- | --- |
| `operation_number` | الرقم المرئي مثل `VRS-000324` |
| `client_id` | صاحب العملية |
| `sale_id` | الفاتورة المرتبطة، أو `NULL` للدفعة الحرة |
| `source_payment_id` | أصل العملية الحرة عند الحاجة |
| `operation_type` | `PRODUCT`, `FREE`, `GENERAL` |

توجد علاقة فريدة بين العميل والبيع، لذلك دفعات المنتج ذات البيع الواحد
يمكن تجميعها تحت عملية مستند واحدة.

### `ClientPayments`

السطر المالي التفصيلي للدفعة:

| الحقل | المعنى |
| --- | --- |
| `sale_id`, `inventory_id` | البيع/المنتج إن كان الدفع مرتبطا به |
| `versement_operation_id` | الوثيقة التي تجمع السطر |
| `amount`, `used_amount` | المبلغ الأصلي والمستهلك |
| `remaining_amount` | قيمة محسوبة: المتاح الباقي |
| `payment_state` | `UNUSED`, `PARTIALLY_USED`, `FULLY_USED` محسوبة |
| `payment_type` | مثل `VERSEMENT_LIBRE`, `ACOMPTE_PRODUIT`, `PAIEMENT_FACTURE` |
| `metal_rate_at_payment`, `purchased_weight`, `metal_purity_at_payment` | معلومات الدفع الموزون |
| `source_payment_id` | versement سابق استعمل في دفع جديد |

### `ClientWalletTransactions`

مسار رصيد/أمانات توافقي يستخدم للإيداع والسحب وبعض فائض الدفعات. لا
يمتلك كل سجل فيه عملية `VersementOperations`، ولذلك ليس لكل حركة محفظة
رقم `VRS`.

## الخزينة والجلسات

| الجدول | الوظيفة |
| --- | --- |
| `TreasuryMetals` | قطع أو أوزان المعدن الفعلي داخل موقع خزينة |
| `RegisterSessions` | جلسة صندوق مفتوحة/مغلقة لمستخدم وموقع |
| `SessionReconciliations` | المتوقع والمعدود والفارق عند الإغلاق |
| `SessionAudits`, `SessionAuditDetails` | عمليات تدقيق الجلسة والعملات |
| `MoneyTransactions` | الحركة النقدية العامة والروابط ببيع/مصروف/دفعة/سند مورد |
| `Expenses` | المصروف وتصنيفه وعملته وموقعه |

## الخدمات والتتبع

| الجدول | الوظيفة |
| --- | --- |
| `Repairs` | إصلاحات العميل وحالاتها والحرفي |
| `ClientGoldDeposits` | ودائع ذهب عينية وحالة الإرجاع |
| `ProductHistory` | تاريخ تغييرات المنتج والإلغاء |
| `SystemLogs` | سجلات النظام والإجراءات |
| `BlackMarketRates` | أسعار سوق العملات المسترجعة |

## Views وفهارس الأداء

| العنصر | الغرض |
| --- | --- |
| `SupplierBalanceView` | جمع رصيد المورد النقدي والذهب والفضة |
| `ZakatEstimationView` | تقدير الوزن/النقد/المستحقات ذات الصلة بالزكاة |
| فهارس `Inventory` | البحث بالباركود وحالة المخزون والوزن/الكمية الواقعية |
| فهرس `Sales.sale_date` | استعلامات التاريخ |
| فهارس الحركات | المورد والخزينة والتواريخ |

## علاقات أساسية

```text
Clients      1 --- * Sales       1 --- * SaleItems * --- 1 Inventory
Clients      1 --- * ClientPayments * --- 0..1 VersementOperations
Sales        1 --- * ClientPayments
Users        1 --- * RegisterSessions --- * MoneyTransactions
Suppliers    1 --- * SupplierTransactions
Suppliers    1 --- * SupplierAccounts 1 --- * SupplierOperations 1 --- * SupplierOperationLines
SupplierOperations 0..1 --- * SupplierTransactions
SupplierOperations 0..1 --- * MoneyTransactions
SupplierOperationLines 0..1 --- 1 Inventory
Users        1 --- * LegacyImportBatches 1 --- * LegacyImportRows
Suppliers / SupplierAccounts 0..1 --- * LegacyImportRows (proposed mapping only)
LegacyImportRows 0..1 --- 1 SupplierOperations (after reconciled publication)
TreasuryLocations 1 --- * MoneyTransactions / TreasuryMetals
```

## قواعد يجب الحفاظ عليها عند التطوير

- لا تعدل `remaining_amount` أو `payment_state` يدويا؛ هما generated.
- أي دفع مرتبط ببيع يجب أن يحدث المال والوزن وحالة التسليم بصورة متناسقة.
- أي إلغاء بيع يجب أن يعيد المخزون ويراجع أثر الصندوق والدفعات المصدرية.
- أي `versement` مرئي يراد البحث عنه برقم يجب ربطه بـ
  `VersementOperations`.
- عمليات raw connection يجب أن تغلق الاتصال وتعمل rollback عند الفشل.
- أرصدة `PartnerInitialBalances` القديمة لا يعاد حذفها وكتابتها من بطاقة
  المورد؛ يعالج التصحيح المالي بسند مدقق يحافظ على الأثر السابق.

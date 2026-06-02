# خطة تغطية `Credit Client 2026.xls` بالكامل

هذه الوثيقة تحدد العمل المطلوب حتى يصبح GoldShop بديلا كاملا لملف
`exel/Credit Client 2026.xls`، وليس مجرد شاشة تشبه Excel. الهدف هو نقل
ديون العملاء القديمة ومطابقتها وتشغيلها داخل البرنامج بدون الرجوع إلى الملف
إلا كأرشيف قراءة فقط.

## الحكم الحالي

الحالة الحالية: غير مكتمل.

يوجد في البرنامج مسار يومي قوي للعملاء والمبيعات والدفعات:

- `Clients`
- `Sales`
- `ClientPayments`
- `VersementOperations`
- `ClientWalletTransactions`
- شاشة `Versements & Dettes`

لكن لا يوجد حاليا مسار كامل خاص بملف `Credit Client 2026.xls` يشمل:

- تحليل الملف وقالب الأعمدة.
- staging آمن قبل الكتابة في الجداول الحية.
- mapping للعملاء والديون والدفعات.
- reconciliation يثبت أن أرصدة Excel تطابق قاعدة البيانات.
- publish ذري قابل للرجوع عند الفشل.
- تقرير توقيع يسمح بجعل ملف Excel للقراءة فقط.

## صورة الملف الحالية

آخر قراءة آمنة للملف دون حفظ بيانات العملاء الخام في git أعطت الصورة الآتية:

| العنصر | القيمة |
| --- | --- |
| الملف | `exel/Credit Client 2026.xls` |
| النوع | Excel 97-2003 `.xls` |
| عدد الأوراق | 1 |
| اسم الورقة | `Feuil1` |
| الصفوف الفيزيائية | 106 |
| الأعمدة الفيزيائية | 11 |
| الصفوف غير الفارغة | 25 |
| الخلايا غير الفارغة | 57 |
| الصيغ | 0 حسب القراءة الحالية |

هذه الأرقام لا تكفي وحدها للنقل. قبل التنفيذ يجب تشغيل محلل read-only جديد
على نسخة مجمدة من الملف وحساب checksum لها، ثم حفظ summary لا يحتوي أسماء
عملاء أو صفوفا خاما.

## تعريف الاكتمال

يعتبر هذا الملف مغطى بالكامل عندما تتحقق الشروط كلها:

1. كل صف دين أو سداد في Excel له قرار واضح: مستورد، مدمج مع عميل موجود،
   مستبعد لأنه عنوان/مجموع/ملاحظة، أو مرفوض بسبب خطأ موثق.
2. كل عميل قديم في الملف مربوط بعميل داخل `Clients` أو بعميل جديد بعد
   مراجعة بشرية.
3. كل مبلغ أصلي، مبلغ مدفوع، مبلغ باق، وزن أصلي، وزن مدفوع، وزن باق، وملاحظة
   مؤثرة محفوظة أو موثقة كغير قابلة للنقل.
4. مجموع الديون النهائية في البرنامج يساوي مجموع Excel ضمن tolerances معلنة.
5. يستطيع المستخدم البحث عن العميل ورؤية نفس الدين القديم من شاشة البرنامج.
6. يمكن تسجيل دفعات لاحقة على الدين القديم من البرنامج فقط.
7. يوجد report/export يثبت المطابقة قبل وبعد النشر.
8. ملف Excel الأصلي يصبح للقراءة فقط بعد فترة مراجعة متوازية وتوقيع المسؤول.

## قرار التصميم المقترح

المسار الموصى به هو استعمال `Sales` كسجل دين تشغيلي، مع وسمه بوضوح كمصدر
قديم من Excel، وليس كبيع يومي جديد.

سبب هذا القرار:

- الدفعات الحالية مربوطة طبيعيا بـ `Sales` عبر `ClientPayments.sale_id`.
- شاشة الديون والدفعات تعرف أصلا كيف تعرض فواتير غير مسددة وجزئية.
- يمكن للبرنامج قبول دفعات لاحقة على الدين القديم بدون بناء مسار دفع مستقل.

لكن هذا القرار يتطلب حراسة مهمة:

- لا تحتسب ديون Excel القديمة كرقم مبيعات يومية جديد.
- لا تغير مخزون `Inventory` ولا تنشئ `SaleItems` وهمية إلا إذا وجد ربط حقيقي
  بمنتج قديم.
- كل تقرير مالي يجب أن يميز `NORMAL` عن `LEGACY_CLIENT_CREDIT`.

البديل الأقل اختلاطا محاسبيا هو إنشاء جدول مستقل مثل `LegacyClientDebts`.
هذا آمن للمحاسبة، لكنه يتطلب تعديلات أوسع في الواجهة والدفعات والتقارير. لذلك
يبقى خيارا احتياطيا إذا رفض المالك تمثيل الديون القديمة كفواتير تاريخية موسومة.

## تغييرات قاعدة البيانات

### 1. توسيع batch العام

الجداول الحالية `LegacyImportBatches` و`LegacyImportRows` تميل حاليا لمسار
الموردين. لتجنب كسر هذا المسار، أضف مجالا واضحا للاستيراد:

```sql
ALTER TABLE LegacyImportBatches
ADD COLUMN import_domain ENUM(
    'SUPPLIER_CREDIT',
    'CLIENT_CREDIT',
    'CLIENT_VERSEMENT',
    'INVENTORY_BASELINE',
    'REPAIR_LEGACY',
    'OTHER'
) NOT NULL DEFAULT 'SUPPLIER_CREDIT';
```

إذا بقي القيد `source_checksum` فريدا وحده، يجب تحويله إلى قيد مركب:

```sql
UNIQUE KEY uq_legacy_import_domain_checksum (import_domain, source_checksum)
```

حتى لا يمنع نفس الملف أو نسخة مشتقة من الظهور في مسارات مختلفة.

### 2. جدول staging خاص بديون العملاء

أضف جدولا جديدا بدلا من حشر بيانات العملاء في أعمدة الموردين:

```sql
CREATE TABLE IF NOT EXISTS LegacyClientCreditRows (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    batch_id BIGINT NOT NULL,
    sheet_name VARCHAR(255) NOT NULL,
    row_number INT NOT NULL,
    row_identity CHAR(64) NOT NULL,
    raw_values_json JSON NULL,
    normalized_values_json JSON NULL,
    proposed_client_id INT NULL,
    proposed_client_name VARCHAR(150) NULL,
    proposed_sale_date DATE NULL,
    proposed_description TEXT NULL,
    proposed_total_amount DECIMAL(15, 2) DEFAULT 0,
    proposed_paid_amount DECIMAL(15, 2) DEFAULT 0,
    proposed_remaining_amount DECIMAL(15, 2) DEFAULT 0,
    proposed_total_weight DECIMAL(10, 3) DEFAULT 0,
    proposed_paid_weight DECIMAL(10, 3) DEFAULT 0,
    proposed_remaining_weight DECIMAL(10, 3) DEFAULT 0,
    proposed_currency_id INT DEFAULT 1,
    proposed_operation_type ENUM(
        'LEGACY_CLIENT_DEBT',
        'LEGACY_CLIENT_PAYMENT',
        'OPENING_BALANCE',
        'NOTE',
        'TOTAL',
        'UNKNOWN'
    ) NOT NULL DEFAULT 'UNKNOWN',
    validation_status ENUM(
        'NEEDS_REVIEW',
        'NEEDS_MAPPING',
        'READY',
        'IGNORED_TOTAL',
        'OUT_OF_SCOPE',
        'INVALID'
    ) NOT NULL DEFAULT 'NEEDS_REVIEW',
    validation_message TEXT NULL,
    published_sale_id INT NULL,
    published_payment_id INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_legacy_client_credit_row_identity (batch_id, row_identity),
    KEY idx_legacy_client_credit_batch_status (batch_id, validation_status),
    KEY idx_legacy_client_credit_client (proposed_client_id),
    FOREIGN KEY (batch_id) REFERENCES LegacyImportBatches(id) ON DELETE CASCADE,
    FOREIGN KEY (proposed_client_id) REFERENCES Clients(id) ON DELETE SET NULL,
    FOREIGN KEY (published_sale_id) REFERENCES Sales(id) ON DELETE SET NULL,
    FOREIGN KEY (published_payment_id) REFERENCES ClientPayments(id) ON DELETE SET NULL
);
```

### 3. وسم الديون القديمة داخل `Sales`

أضف أعمدة مصدر إلى `Sales` حتى لا تختلط الديون القديمة بالمبيعات اليومية:

```sql
ALTER TABLE Sales
ADD COLUMN source_type ENUM('NORMAL', 'LEGACY_CLIENT_CREDIT', 'LEGACY_OPENING_BALANCE')
    NOT NULL DEFAULT 'NORMAL',
ADD COLUMN legacy_import_batch_id BIGINT NULL,
ADD COLUMN legacy_import_row_id BIGINT NULL,
ADD COLUMN legacy_source_ref VARCHAR(120) NULL,
ADD COLUMN legacy_description TEXT NULL,
ADD COLUMN legacy_imported_at DATETIME NULL;
```

ثم أضف فهارس:

```sql
CREATE INDEX idx_sales_source_type_date ON Sales (source_type, sale_date);
CREATE INDEX idx_sales_legacy_batch ON Sales (legacy_import_batch_id);
```

أي تقرير مبيعات يومي يجب أن يستعمل `source_type = 'NORMAL'` افتراضيا، ويعرض
الديون القديمة فقط عندما يطلب المستخدم ذلك صراحة.

### 4. وسم دفعات Excel القديمة

عند وجود مبلغ مدفوع داخل نفس صف Excel، انشره كـ `ClientPayments` مرتبط بنفس
الفاتورة التاريخية:

- `payment_type = 'LEGACY_CLIENT_PAYMENT'`
- `used_amount = amount`
- `notes` يحتوي مرجع الاستيراد دون بيانات خام زائدة.
- `payment_date` يأخذ تاريخ الصف إن وجد، وإلا تاريخ cutover موثق.

إذا كان الصف يمثل رصيدا افتتاحيا فقط، لا تنشئ دفعة قديمة؛ اترك
`paid_amount = 0` و`final_amount = remaining_amount`.

## مديرو قاعدة البيانات المطلوبون

أضف ملفات جديدة أو ما يعادلها حسب نمط المشروع:

| الملف المقترح | الوظيفة |
| --- | --- |
| `database/legacy_client_credit_analyzer.py` | قراءة `.xls` read-only، تحديد العناوين والصفوف والأنواع دون كتابة قاعدة البيانات |
| `database/legacy_client_credit_import_manager.py` | إنشاء batch وstaging rows، وحساب checksum، وتطبيق validations |
| `database/legacy_client_credit_reconciliation_manager.py` | مقارنة Excel staged مع `Clients`, `Sales`, `ClientPayments` |
| `database/legacy_client_credit_publish_manager.py` | نشر batch ذري إلى `Sales` و`ClientPayments` أو opening balances |
| `database/legacy_client_credit_report_manager.py` | تصدير تقرير المطابقة وتقرير الفروقات |

قواعد مهمة:

- لا يسمح publish إذا بقي أي صف `NEEDS_REVIEW`, `NEEDS_MAPPING`, أو `INVALID`.
- publish يعمل داخل transaction واحدة.
- إذا فشل أي insert أو update، يجب rollback كامل.
- لا يحذف publish أي سجل عميل أو بيع موجود.
- إعادة نشر نفس batch ممنوعة بعد `PUBLISHED`.
- أي override يحتاج صلاحية وسبب مكتوب.

## خوارزمية التحليل

المحلل يجب أن يقرأ الملف دون حفظ الصفوف الخام في git، وينتج داخل قاعدة البيانات
فقط:

1. checksum للملف.
2. أسماء الأوراق وأبعادها.
3. خريطة أعمدة مرشحة.
4. عدد الصفوف حسب النوع.
5. عدد الصفوف الغامضة.
6. مجاميع staged للمبلغ والوزن.

تصنيف الصفوف:

| النوع | المعنى |
| --- | --- |
| `LEGACY_CLIENT_DEBT` | صف يمثل دين عميل أو فاتورة قديمة |
| `LEGACY_CLIENT_PAYMENT` | صف يمثل سدادا مستقلا، إن ظهر في الملف |
| `OPENING_BALANCE` | رصيد افتتاحي صاف للعميل |
| `TOTAL` | صف مجموع لا ينشر |
| `NOTE` | ملاحظة أو عنوان |
| `UNKNOWN` | يحتاج مراجعة |

قواعد validation:

- العميل الفارغ: `INVALID`.
- مبلغ إجمالي سالب دون تفسير: `NEEDS_REVIEW`.
- `paid_amount > total_amount`: `NEEDS_REVIEW`.
- `remaining_amount` لا يساوي `total_amount - paid_amount` ضمن tolerance: `NEEDS_REVIEW`.
- وجود وزن ومبلغ معا دون وضوح هل الباقي نقدي أم ذهبي: `NEEDS_REVIEW`.
- صف مجموع أو عنوان: `IGNORED_TOTAL`.

## قواعد المطابقة مع العملاء

يجب ألا ينشئ النظام عملاء مكررين تلقائيا بسبب اختلاف بسيط في الاسم.

المطلوب:

1. تطبيع الاسم للمقارنة فقط: حذف المسافات الزائدة، توحيد الحروف، تجاهل اختلاف
   case للأحرف اللاتينية.
2. اقتراح أفضل عميل موجود مع درجة ثقة.
3. إذا كانت الثقة عالية، اجعل الصف `READY` لكن اترك إمكانية التغيير.
4. إذا ظهرت أكثر من مطابقة قريبة، اجعل الصف `NEEDS_MAPPING`.
5. إذا لم يوجد عميل، اعرض خيار إنشاء عميل جديد عند publish، بعد موافقة المستخدم.
6. احفظ قرار الربط في staging حتى لا يتغير بصمت عند إعادة فتح wizard.

## قواعد النشر إلى `Sales`

### وضع `HISTORICAL_ROWS`

ينشئ النظام فاتورة تاريخية موسومة لكل صف دين جاهز:

- `client_id`: العميل المربوط.
- `sale_date`: تاريخ Excel إن وجد، وإلا `cutoff_date`.
- `source_type = 'LEGACY_CLIENT_CREDIT'`.
- `total_amount = proposed_total_amount`.
- `final_amount = proposed_total_amount`.
- `paid_amount = proposed_paid_amount`.
- `remaining_weight = proposed_remaining_weight`.
- `paid_weight = proposed_paid_weight`.
- `payment_status`:
  - `Paid` إذا كان الباقي صفرا.
  - `Partial` إذا وجد مدفوع وباقي.
  - `Unpaid` إذا لم يوجد مدفوع.
- `legacy_description`: الوصف أو الملاحظة المنقحة.

إذا كان هناك مبلغ مدفوع في الصف، أنشئ `ClientPayments` تاريخيا مربوطا بنفس
`sale_id`.

### وضع `OPENING_BALANCE`

ينشئ النظام فاتورة افتتاحية واحدة لكل عميل تمثل الرصيد الصافي فقط:

- يستعمل هذا الوضع إذا قرر المالك عدم نقل التفاصيل.
- يجب أن تبقى تفاصيل الصفوف في staging والتقرير.
- يجب حفظ سبب اختيار هذا الوضع في `override_reason` أو حقل مخصص.

## واجهة المستخدم المطلوبة

أضف wizard جديدا في مكان منطقي مثل:

- `Versements & Dettes`
- أو `Parametres > Import Excel`
- أو شاشة legacy import عامة إذا تم توحيد المسارات.

الخطوات:

1. اختيار الملف:
   - يقبل `.xls`.
   - يعرض checksum واسم الملف وتاريخ التحليل.
   - يمنع الكتابة في الجداول الحية في هذه الخطوة.
2. تحليل:
   - عدد الصفوف، الأعمدة، الصفوف الجاهزة، الصفوف الغامضة.
   - تحذير واضح أن هذا ليس publish.
3. mapping:
   - ربط الأعمدة بمعانيها: العميل، التاريخ، الوصف، الوزن، المبلغ، المدفوع،
     الباقي، الملاحظة.
   - حفظ mapping داخل batch.
4. مطابقة العملاء:
   - جدول يعرض الصف، اسم Excel، العميل المقترح، الثقة، الحالة.
   - أزرار: ربط بعميل موجود، إنشاء عميل جديد، تجاهل الصف، وسم كمجموع.
5. reconciliation:
   - مجموع Excel staged.
   - مجموع ما سينشر.
   - الفروقات حسب العميل وحسب العملة/الوزن.
6. publish:
   - اختيار `HISTORICAL_ROWS` أو `OPENING_BALANCE`.
   - عرض ملخص نهائي.
   - طلب صلاحية publish.
   - منع الزر إذا بقيت صفوف غير جاهزة.
7. تقرير:
   - تصدير XLSX/PDF للمطابقة.
   - حفظ رقم batch داخل التقرير.

## دمجها مع شاشة العملاء والدفعات

بعد publish يجب تحديث شاشة `Versements & Dettes` بحيث:

- تعرض الديون القديمة الموسومة كبنود دين قابلة للبحث.
- تضع badge واضحا مثل `Ancien Excel` أو `Credit Client legacy`.
- تسمح بفتح تفاصيل العميل من نفس السطر.
- تسمح بتسجيل دفعة جديدة على الدين القديم بنفس مسار الدفع الحالي.
- تعرض رقم batch أو مرجع المصدر عند فتح التفاصيل.
- توفر فلتر: كل السجلات، المبيعات اليومية، الديون القديمة، الديون المفتوحة.

شاشة تفاصيل العميل يجب أن تعرض:

- إجمالي الدين اليومي.
- إجمالي دين Excel القديم المفتوح.
- إجمالي الرصيد/الدفعات الحرة.
- سجل الدفعات المرتبطة بالديون القديمة.

## الصلاحيات والتدقيق

أضف صلاحيات جديدة:

| الصلاحية | الاستخدام |
| --- | --- |
| `client_credit_import` | تحليل الملف وإنشاء staging |
| `client_credit_map` | تعديل mapping وربط العملاء |
| `client_credit_publish` | نشر batch إلى الجداول الحية |
| `client_credit_override` | قبول فرق أو صف غامض مع سبب |
| `client_credit_export` | تصدير تقرير المطابقة |

كل عملية يجب أن تسجل في `SystemLogs` أو audit مكافئ:

- تحليل ملف.
- تعديل mapping.
- تغيير حالة صف.
- publish.
- override.
- export reconciliation.

## التقارير المطلوبة

قبل إيقاف Excel يجب أن توجد هذه التقارير:

1. تقرير batch summary:
   - checksum.
   - عدد الصفوف.
   - الجاهز/الغامض/المرفوض/المجموع.
   - المستخدم والتاريخ.
2. تقرير reconciliation:
   - مجموع Excel staged.
   - مجموع GoldShop بعد publish.
   - الفرق.
   - tolerance.
3. تقرير client statement:
   - لكل عميل: الديون القديمة، المدفوع، الباقي، الدفعات الجديدة بعد النقل.
4. تقرير unresolved rows:
   - الصفوف التي لم تنشر وسببها.
5. تقرير cutover:
   - قرار `HISTORICAL_ROWS` أو `OPENING_BALANCE`.
   - تاريخ جعل Excel للقراءة فقط.
   - توقيع المسؤول.

## الاختبارات المطلوبة

أضف fixtures مجهولة لا تحتوي أسماء أو بيانات حقيقية.

اختبارات قاعدة البيانات:

- تحليل ملف `.xls` صغير بنفس شكل `Credit Client`.
- صف دين كامل.
- صف بسداد جزئي.
- صف مدفوع بالكامل.
- صف فيه مبلغ ووزن غامض يبقى `NEEDS_REVIEW`.
- صف مجموع لا ينشر.
- عميل مطابق تلقائيا.
- عميل يحتاج mapping.
- إنشاء عميل جديد عند publish.
- فشل publish في منتصف العملية يؤدي إلى rollback كامل.
- منع publish لنفس batch مرتين.
- منع publish دون صلاحية.

اختبارات الواجهة:

- wizard لا يكتب في القاعدة قبل publish.
- زر publish disabled عند وجود صفوف غير جاهزة.
- شاشة mapping تحفظ قرارات المستخدم.
- شاشة `Versements & Dettes` تعرض دين legacy بعد publish.
- يمكن تسجيل دفعة جديدة على دين legacy.

اختبارات التقارير:

- تقرير المطابقة يعرض الفرق صفر عند البيانات السليمة.
- تقرير unresolved rows لا يحتوي صفوفا منشورة.
- تقارير المبيعات اليومية تستبعد `LEGACY_CLIENT_CREDIT` افتراضيا.

## خطة التنفيذ

### `CC-00` - baseline آمن

- جمد نسخة Excel.
- احسب checksum.
- أنشئ محلل read-only لا يحفظ بيانات خام في git.
- وثق شكل الأعمدة والصفوف والمجاميع.

القبول: يوجد summary آمن ويمكن إعادة إنتاجه.

### `CC-01` - schema

- أضف `import_domain` إلى `LegacyImportBatches`.
- أضف `LegacyClientCreditRows`.
- أضف أعمدة source إلى `Sales`.
- أضف فهارس مناسبة.

القبول: schema initializer يعمل على قاعدة جديدة وقاعدة موجودة.

### `CC-02` - analyzer and staging

- نفذ analyzer للملف.
- نفذ import manager يحفظ staging فقط.
- أضف validation statuses.

القبول: يمكن staging للملف دون أي تغيير في `Sales` أو `ClientPayments`.

### `CC-03` - client matching

- نفذ مطابقة العملاء.
- أضف قرارات mapping محفوظة.
- امنع duplicate clients غير المراجعة.

القبول: كل صف يصبح `READY` أو له سبب واضح.

### `CC-04` - reconciliation

- احسب مجاميع Excel staged.
- احسب مجاميع ما سينشر.
- احسب الفروق والتجاوزات.

القبول: لا يمكن publish مع فرق غير مصرح به.

### `CC-05` - publish

- انشر `HISTORICAL_ROWS`.
- انشر `OPENING_BALANCE`.
- أضف rollback وidempotency guards.

القبول: batch واحد ينتج ديون قابلة للدفع داخل البرنامج.

### `CC-06` - UI wizard

- أضف wizard كامل.
- أضف شاشة mapping.
- أضف شاشة reconciliation.
- أضف export للتقرير.

القبول: المستخدم يستطيع إكمال النقل دون لمس SQL.

### `CC-07` - integration

- أظهر legacy debts في `Versements & Dettes`.
- أضف filters وbadges.
- أضفها في تفاصيل العميل.
- تأكد أن تقارير المبيعات اليومية لا تحتسبها كمبيعات جديدة.

القبول: المستخدم يستغني عن فتح Excel لمعرفة دين العميل.

### `CC-08` - acceptance and cutover

- شغل migration على test DB.
- راجع الفروقات.
- شغل فترة متوازية.
- اجعل Excel read-only بعد التوقيع.

القبول: قرار مكتوب أن `Credit Client 2026.xls` مستبدل بالكامل أو مؤرشف بسبب
واضح.

## مخاطر يجب إغلاقها

| الخطر | المعالجة |
| --- | --- |
| احتساب الديون القديمة كمبيعات يومية | `source_type` وفلاتر تقارير افتراضية |
| إنشاء عملاء مكررين | matching مع حالة `NEEDS_MAPPING` |
| خلط الوزن بالنقد | validations وحقول منفصلة للمبلغ والوزن |
| اختلاف مجموع Excel عن البرنامج | reconciliation قبل publish وبعده |
| فقدان أثر الملف الأصلي | checksum وbatch reports |
| نشر جزئي عند خطأ | transaction وrollback |
| تعديل Excel بعد النقل | read-only cutover وتقرير توقيع |

## شروط إغلاق المهمة

- [ ] schema محدث ومختبر.
- [ ] analyzer يقرأ `Credit Client 2026.xls`.
- [ ] staging لا يكتب في الجداول الحية.
- [ ] mapping العملاء يعمل ويحفظ القرارات.
- [ ] reconciliation يظهر مجموع Excel مقابل GoldShop.
- [ ] publish يعمل في transaction واحدة.
- [ ] legacy debts تظهر في شاشة العملاء والدفعات.
- [ ] يمكن دفع دين legacy من البرنامج.
- [ ] تقارير المبيعات تستبعد legacy افتراضيا.
- [ ] تقرير cutover موقع.
- [ ] Excel أصبح read-only أو مؤرشفا مع السبب.

بعد إغلاق هذه القائمة فقط يمكن اعتبار `Credit Client 2026.xls` مغطى بالكامل.

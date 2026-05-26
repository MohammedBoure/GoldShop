# المستخدمون والصلاحيات

## نموذج الوصول

تخزن الحسابات في جدول `Users`:

| الحقل | الاستخدام |
| --- | --- |
| `username` | اسم تسجيل الدخول الفريد |
| `password_hash` | hash كلمة مرور سطح المكتب |
| `full_name` | اسم الموظف |
| `role` | `Admin`, `Manager`, `Sales`, `Artisan` |
| `is_active` | منع الدخول دون حذف الحساب |
| `permissions` | قائمة JSON لمفاتيح الصلاحيات |

في الواجهة:

- المستخدم ذو الدور `Admin` يمر من تحقق الصلاحيات لكل الأقسام.
- المستخدمون الآخرون يرون ويستعملون فقط المفاتيح الممنوحة في
  `permissions`.
- توسيع الصلاحيات يضيف مفاتيح الآباء اللازمة لإظهار القسم الذي يحتوي
  الإجراء المسموح.

الدور النصي وحده لا يمنح المستخدم غير `Admin` كل وظيفة متوقعة؛ راجع
قائمة الصلاحيات أو طبّق profile مناسب.

## ملفات الصلاحيات الجاهزة

يعرف `permission_profiles.py` profiles يمكن تطبيقها عند تجهيز موظف:

| profile | الاسم في الواجهة | نطاقه |
| --- | --- | --- |
| `sales_counter` | `Vendeur caisse` | POS والجلسة والبيع والـ versements المعتادة |
| `sales_supervisor` | `Responsable vente` | البيع مع الخصومات والإلغاء والتاريخ والتقارير والتصحيح |
| `inventory_operator` | `Operateur stock` | عرض المخزون وإضافة المنتج وطباعة الملصقات |
| `inventory_manager` | `Responsable stock` | إدارة المخزون والكلفة والبيانات الأساسية |
| `backoffice_manager` | `Gestion back-office` | الشركاء والمالية والورشة والتقارير |
| `admin_full` | `Administrateur complet` | كل المفاتيح المعروفة والمكتشفة |

يمكن حفظ profiles مخصصة في:

```text
config/permission_profiles.json
```

أو تغيير مسار الملف عبر:

```text
GOLDSHOP_PERMISSION_PROFILES_PATH
```

## مجموعات الصلاحيات الرئيسة

| القسم | مفاتيح نموذجية |
| --- | --- |
| لوحة القيادة | `nav_dashboard`, `dashboard_view`, `act_view_stats` |
| المخزون | `nav_inventory`, `tab_inv_list`, `tab_inv_form`, `act_inv_add`, `act_inv_edit`, `act_inv_delete`, `act_inv_print`, `act_inv_cost` |
| المبيعات | `nav_sales`, `sales_view`, `act_session_open`, `act_session_close`, `act_pos_discount`, `act_pos_cancel` |
| الدفعات والديون | `nav_versement`, `act_sale_correction` |
| الشركاء | `nav_partners`, `tab_clients`, `tab_suppliers` وإجراءات الإضافة/التعديل/الحذف |
| الورشة | `nav_services`, `tab_repairs`, `tab_artisans`, إجراءات الإصلاح والحرفي |
| المالية | `nav_finance`, `finance_view`, `tab_treasury_ops`, `tab_cashbox`, `tab_expenses` |
| التقارير والتاريخ | `nav_reports`, `act_report_export`, `nav_history`, تبويبات التاريخ |
| البيانات الأساسية | `nav_data`, تبويبات المعدن والفئة والعملة والموقع وإجراءات الإدارة |
| الأدوات | `tool_calculator`, `tool_audit`, `tool_zakat`, `tool_market_prices` |
| الإعدادات | `nav_settings`, `tab_config`, `tab_users`, `tab_system_logs` |

القائمة الدقيقة والمتطورة موجودة في `permissions_catalog.py`.

### صلاحيات دفتر المورد

تتحقق خدمات المورد الحساسة من المفاتيح التالية داخل طبقة التنفيذ، إضافة
إلى ربط أزرار الواجهة بها:

| المفتاح | الإجراء |
| --- | --- |
| `supplier_operation_create` | إنشاء حساب فرعي أو سند توريد/أجرة |
| `supplier_payment_post` | اعتماد دفع أو fixing أو مرتجع مورد |
| `supplier_statement_view` | قراءة كشف المورد والتقارير |
| `supplier_statement_export` | تصدير كشف أو تقرير مطابقة |
| `supplier_import_stage` | تحليل الملف وحفظ staging وmapping |
| `supplier_import_publish` | المطابقة والنشر التشغيلي للدفعة |
| `supplier_reconciliation_override` | قبول فرق فوق tolerance بسبب مكتوب |
| `supplier_operation_reverse` | عكس سند قابل للعكس مع السبب |

تسجل هذه العمليات في `SystemLogs` بهوية المستخدم. لا تمنح صلاحيات
الاستيراد أو الـ override لمستخدم التشغيل اليومي إلا للحاجة وبمراجعة.

## الصلاحيات المكتشفة تلقائيا

يمكن للتطبيق اكتشاف عناصر UI إضافية وقت التشغيل وربطها بسجل محلي:

```text
runtime/auto_permissions_registry.json
```

يمكن تغيير هذا المسار عبر:

```text
GOLDSHOP_AUTO_PERMISSIONS_REGISTRY
```

يستطيع المسؤول تحديث الاكتشاف من إعدادات العرض. هذه الميزة مفيدة عند
تخصيص الواجهة، لكنها تتطلب مراجعة profiles بعد إضافة أزرار أو شاشات حساسة.

## إعداد مستخدم متجر

مسار مقترح:

1. أنشئ حسابا منفصلا لكل موظف.
2. طبق profile الأقرب إلى عمله.
3. احذف صلاحيات الإلغاء أو التصحيح أو الاطلاع على التكلفة إن لم يحتجها.
4. اختبر الدخول بالحساب وتأكد من غياب الأقسام غير المسموحة.
5. احتفظ بحساب إدارة منفصل ولا تستخدمه في البيع اليومي.
6. عطّل الحساب فور مغادرة الموظف بدلا من مشاركة كلمة المرور.

## تحذيرات أمنية حالية

تشفير كلمات مرور سطح المكتب في `database/user_manager.py` يستخدم حاليا
`SHA-256` مباشرا دون salt أو KDF بطيء. هذا أضعف من المطلوب عند تسريب قاعدة
البيانات. أما كلمة مرور API في `web_security.py` فتستخدم Werkzeug
`pbkdf2:sha256:600000`.

قبل نشر تجاري ينبغي:

- ترقية كلمات مرور `Users` إلى hashing مخصص لكلمات المرور مثل PBKDF2 أو
  Argon2 أو scrypt مع migration آمن.
- فرض كلمات مرور قوية وعدم مشاركة الحسابات.
- تسجيل ومراجعة الإجراءات ذات الأثر المالي.
- اعتبار صلاحية التصحيح والإلغاء والخزينة صلاحيات عالية الحساسية.

# المعمارية

## نظرة عامة

GoldShop تطبيق متعدد الواجهات فوق قاعدة MySQL واحدة:

```text
                 +--------------------+
                 |     MySQL DB       |
                 +---------+----------+
                           |
                 +---------v----------+
                 | database/ managers |
                 +----+-----------+---+
                      |           |
        +-------------v--+     +--v--------------+
        | PySide6 Desktop |     | Flask Web/API  |
        | ui/ + main.py   |     | app.py         |
        +-----------------+     +----------------+
```

واجهة سطح المكتب هي الواجهة التشغيلية الأساسية. خادم Flask يبدأ داخل
خيط daemon بعد تسجيل الدخول الناجح، ويستخدم نفس قاعدة البيانات لعرض صفحات
المتابعة وAPI.

## نقاط الدخول

| الملف | الدور |
| --- | --- |
| `main.py` | يضبط مسار التشغيل، ينشئ Qt، يختبر قاعدة البيانات، يعرض الدخول، يفتح النافذة ويشغل Flask |
| `app.py` | ينشئ `flask_app` وmanagers الخاصة بالويب والمسارات والقواعد الأمنية |
| `scripts/build/pyinstaller.py` | بناء تطبيق Windows مجمع |

## طبقة قاعدة البيانات

### `Database`

`database/base/database.py` يقدم Singleton واحدا:

- يقرأ `.env`.
- يتأكد من وجود قاعدة البيانات.
- ينشئ `ConnectionManager`.
- يشغل `SchemaInitializer`.
- يعرض عمليات النسخ والأرشيف وإعادة الضبط.

### الاتصال

`ConnectionManager` يوفر:

- MySQL pool باسم `jewel_pool` وحجم `10`.
- SQLAlchemy engine لتقارير/تصدير `pandas`.
- context manager يعمل commit عند النجاح وrollback لأخطاء connector.
- اتصال raw للمسارات التي تدير transaction والقفل يدويا.

### Managers

`database/__init__.py` يعرّف `LabDataManager`، وهو facade يحمل manager عند
أول استخدام:

| المجموعة | managers أمثلة |
| --- | --- |
| بيانات أساسية | `MetalTypeManager`, `CategoryManager`, `CurrencyManager`, `StorageLocationManager` |
| تجارة | `InventoryManager`, `SalesManager`, `ClientPaymentManager`, `SupplierManager` |
| مالية | `TreasuryManager`, `TreasuryMetalsManager`, `CashBoxManager`, `ExpenseManager` |
| تشغيل | `SessionManager`, `ReconciliationManager`, `ReportsManager`, `HistoryManager` |
| خدمات | `RepairManager`, `GoldDepositManager`, `SystemLogManager` |

فصل المبيعات داخليا إلى:

- `sale_writer.py`: إنشاء البيع والحذف والتصحيح.
- `sale_payment_processor.py`: الأقساط ودفعات العناصر المحجوزة وإعادة الحساب.
- `sale_reader.py`: الاستعلامات وعرض الفواتير والـ versements.

## واجهة سطح المكتب

`ui/main_window.py` مسؤول عن:

- إنشاء الشريط الجانبي والصفحات المؤجلة التحميل.
- تقييد الأقسام والتبويبات حسب صلاحيات المستخدم.
- تطبيق تخصيص التصميم والتكبير.
- بدء النسخ التلقائي وDuckDNS.
- فتح الأدوات مثل الحاسبة وتدقيق الصندوق والزكاة وسوق العملات.

أقسام الواجهة مرتبطة بمفاتيح صلاحية مثل:
`nav_inventory`, `nav_sales`, `nav_versement`, `nav_finance`,
`nav_settings`.

التحميل المؤجل للصفحات والتحديث المحدود زمنيا يقللان عمل الواجهة عند التنقل
وعند وجود بيانات كثيرة.

## واجهة الويب

`app.py` يبني واجهتين:

- صفحات HTML: `/sales`, `/versements`, `/inventory`, `/finance`.
- JSON API يبدأ عادة بـ `/api/v1/`.

تستعمل صفحات الويب ملفات `templates/` وملفات الترجمة:

```text
translations/ar.json
translations/fr.json
```

اللغة تحسم من `?lang=ar|fr` ثم cookie ثم `Accept-Language`. العربية
`rtl` والفرنسية `ltr`.

## العمليات الخلفية

| العملية | الملف | متى تبدأ |
| --- | --- | --- |
| Flask server | `main.py` | بعد الدخول بحوالي 1.5 ثانية |
| النسخ التلقائي | `database/auto_backup_worker.py` | بعد فتح النافذة بحوالي 3 ثوان |
| DuckDNS | `duckdns_updater.py` عبر `MainWindow` | بعد حوالي 4.5 ثوان إذا كان مفعلا |

عند إغلاق النافذة يوقف التطبيق مؤقت DuckDNS وعامل النسخ الاحتياطي.

## المستندات والطباعة

| الوحدة | الدور |
| --- | --- |
| `ui/tools/invoice_generator.py` | إنشاء PDF للفواتير وBons de Versement |
| `ui/tools/print_functions.py` | رسم وطباعة الإيصالات الحرارية |
| `ui/widgets/settings/thermal_printer_tab.py` | إعداد معاينة وطابعة الإيصال |
| `ui/widgets/settings/label_printer_tab.py` | تصميم ملصق المنتج وطباعته |
| `ui/dialogs/customer_detail_dialog/_print_handler.py` | تجميع بيانات العميل وتحويلها إلى مستند |

## مسارات الملفات الخارجية

في وضع المصدر تحفظ الملفات قرب جذر المشروع. في وضع PyInstaller تستخدم
المجلد المجاور للتطبيق التنفيذي:

| الملف/المجلد | الاستخدام |
| --- | --- |
| `.env` | بيانات الاتصال |
| `config.json` | إعدادات المتجر والطباعة والوصول |
| `app.log` | log دوار بحد 2MB وثلاث نسخ احتياطية |
| `runtime/` | جلسات وحالة واجهة محلية |
| `factures/` | ملفات PDF الافتراضية |
| `archive_view.flag` | إشارة وضع عرض الأرشيف |

## حدود معمارية حالية

- سطح المكتب وخادم الويب يعملان في العملية نفسها؛ تعطل العملية يؤثر عليهما
  معا.
- Flask يبدأ مستمعا على كل الواجهات `0.0.0.0` عندما يبدأ التطبيق.
- إعدادات حساسة متعددة موجودة في ملفات محلية يجب حمايتها خارج الكود.
- بعض managers تستخدم معاملات raw وبعضها context manager؛ أي تعديل لمسار
  مالي يحتاج اختبارات transaction متخصصة.

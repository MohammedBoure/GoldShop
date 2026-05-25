# التثبيت والإعداد

## بيئة التشغيل

التطبيق موجّه حاليا إلى Windows:

- الواجهة مبنية بـ `PySide6`.
- طباعة الملصقات والطباعة الحرارية تستخدم `pywin32` أو Qt Printer.
- قاعدة البيانات هي MySQL.
- خادم Flask مدمج ويبدأ في الخلفية بعد دخول المستخدم إلى سطح المكتب.

## المتطلبات

| العنصر | المطلوب |
| --- | --- |
| Python | بيئة حديثة؛ شغلت الاختبارات الحالية على Python 3.12 |
| MySQL | خادم محلي أو على شبكة موثوقة، بترميز `utf8mb4` |
| طابعة | اختيارية للتشغيل، مطلوبة للطباعة الفعلية |
| شبكة | مطلوبة فقط للوصول البعيد أو DuckDNS أو مصادر سعر السوق |

المكتبات المدرجة في `requirements.txt`:

```text
Flask, PySide6, mysql-connector-python, python-dotenv, SQLAlchemy,
pandas, qtawesome, pyautogui, requests, bs4, pywin32,
python-barcode, Pillow, matplotlib
```

تشفير نسخ ZIP التلقائية يعتمد اختياريا على `pyzipper`. من دون هذه الحزمة
ينشئ التطبيق النسخة ولكنه يسجل تحذيرا بأن كلمة مرور النسخة لم تطبق.

## تثبيت بيئة التطوير

من جذر المشروع:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

للبناء التنفيذي قد تحتاج إضافة:

```powershell
python -m pip install pyinstaller pyzipper
```

## إعداد MySQL

يقرأ التطبيق الاتصال من ملف `.env` الخارجي عبر
`database/base/connection.py`. في وضع المصدر يكون الملف في جذر المشروع،
وفي إصدار PyInstaller يكون بجانب الملف التنفيذي.

مثال دون أسرار حقيقية:

```dotenv
DB_HOST=localhost
DB_PORT=3306
DB_USER=goldshop_app
DB_PASSWORD=a-strong-private-password
DB_NAME=JewelleryDB
READ_API_ALLOWED_ORIGINS=http://localhost:8000
```

القيم الافتراضية عند غياب الحقول هي `localhost`، المنفذ `3306`، المستخدم
`root` وقاعدة `JewelleryDB`. هذه الافتراضات مناسبة للتطوير فقط. في الإنتاج:

1. أنشئ مستخدم MySQL خاصا بالتطبيق.
2. امنحه الصلاحيات اللازمة على قاعدة التطبيق فقط.
3. لا تضع `.env` أو نسخ البيانات في مستودع عام.
4. اجعل الاتصال البعيد بقاعدة البيانات محصورا بالشبكة الخاصة.

## التهيئة الأولى لقاعدة البيانات

عند إنشاء `Database()` لأول مرة:

1. يتحقق التطبيق من وجود قاعدة البيانات وينشئها عند الحاجة.
2. ينشئ Connection Pool بحجم `10`.
3. ينشئ أو يحدث الجداول والـ views والفهارس.
4. يزرع بيانات مرجعية مثل العملات وبعض عيارات المعادن وفئات المصروف.
5. ينشئ مستخدم الإدارة الأولي `admin / admin123`.
6. يخزن بصمة المخطط في جدول `AppMetadata` لتقليل عمل التهيئة في التشغيل التالي.

بعد التشغيل الأول، غيّر كلمة مرور `admin` فورا من واجهة المستخدمين.

## تشغيل التطبيق

```powershell
python main.py
```

التسلسل:

1. يضبط مجلد التشغيل إلى مجلد التطبيق.
2. يختبر اتصال قاعدة البيانات ويهيئ managers.
3. يعرض نافذة تسجيل الدخول.
4. بعد الدخول يعرض الواجهة الرئيسية.
5. بعد نحو 1.5 ثانية يبدأ Flask على `0.0.0.0:8000`.
6. بعد فتح النافذة يبدأ عامل النسخ التلقائي ومؤقت DuckDNS إن كانا مفعلين.

## `config.json`

يخزن الملف إعدادات المتجر والواجهة والطباعة والوصول الاختياري. إذا لم
يوجد، ينشئ `config.py` بنية دنيا لإعدادات الطباعة واللغات، ثم توسعها شاشة
الإعدادات عند الحفظ.

أهم المفاتيح المستخدمة:

| المفتاح | الغرض |
| --- | --- |
| `shop_name`, `shop_address`, `shop_phone` | رأس الفاتورة |
| `shop_rc`, `shop_nif`, `currency` | بيانات المستند المالي |
| `invoice_path` | مسار PDFs، افتراضيا `./factures` |
| `default_gold_purity`, `default_silver_purity` | عيار الذهب والفضة الافتراضي في بعض عمليات الخزينة |
| `zoom_level` | تكبير الواجهة من `60` إلى `180` بالمئة |
| `ui_customization` | الألوان، QSS، ترتيب الشريط والتبويبات وإخفاؤها |
| `thermal_config` | الطابعة الحرارية ونمط الإيصال |
| `label_config` | أبعاد وتصميم ملصقات المنتج والباركود |
| `pdf_config` | تصميم مستندات PDF وعرض الحقول وQR/Barcode |
| `auto_backup_enabled`, `auto_backup_interval` | تفعيل وفاصل النسخ التلقائي |
| `backup_paths`, `auto_backup_password` | وجهات النسخ وكلمة مرور ZIP الاختيارية |
| `web_access.password_hash` | hash كلمة مرور API، لا يخزن النص الصريح |
| `duckdns` | الدومين والـ token والحالة وآخر عنوان IP |

يعامل `config.json` كملف حساس لأنه قد يتضمن token لـ DuckDNS وإعدادات وصول.

## إعداد الطباعة

تحت `Parametres > Configuration` توجد أقسام:

| القسم | ما يتم ضبطه |
| --- | --- |
| `Imprimante Thermique` | اسم الطابعة، عرض الورق، نص الرأس/التذييل، ملف التصميم |
| `Imprimante Etiquettes` | مقاس الملصق، موضع العناصر، barcode، themes وطباعة اختبار |
| `Parametres PDF` | مقاس الصفحة، الألوان، النصوص، الشعار، QR/Barcode وسياسات الوثيقة |

المستندات PDF تحفظ افتراضيا داخل `factures/<client>/`. تأكد من صلاحية
الكتابة في المسار، ومن اختيار طابعة صحيحة قبل التسليم للمستخدم النهائي.

## بناء تطبيق Windows

سكربت البناء هو `scripts/build/pyinstaller.py`:

```powershell
python scripts\build\pyinstaller.py
```

السكربت يبني إصدار `onedir` باسم `GOLDSHOP` في `dist/GOLDSHOP`، وينسخ
`.env` و`config.json` الموجودين محليا إلى مجلد الإصدار، وينشئ المجلدات
`runtime`, `documents`, `exports`, `factures`.

تنبيه: نسخ `.env` و`config.json` إلى مجلد توزيع يعني أن بناء الإنتاج قد
يتضمن أسرارا. أنشئ ملف إعداد خاصا بالعميل أو احذف الأسرار قبل تسليم الحزمة.

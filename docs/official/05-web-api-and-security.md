# الويب وAPI والأمان

## تشغيل خادم الويب

بعد تسجيل الدخول من تطبيق سطح المكتب، يبدأ `main.py` خادم Flask في خيط
خلفي على:

```text
host: 0.0.0.0
port: 8000
```

هذا يسمح لأجهزة الشبكة بالوصول إليه إذا سمح firewall. لا تفترض أن وجوده
محليا فقط يحميه؛ إن كان الجهاز متصلا بشبكة أخرى فيجب ضبط الوصول.

## صفحات HTML

| المسار | الصفحة |
| --- | --- |
| `/` أو `/sales` | عرض المبيعات |
| `/versements` | عرض الدفعات والديون |
| `/inventory` | عرض المخزون |
| `/finance` | عرض المالية |

صفحات HTML نفسها تعرض القالب، بينما جلب بيانات `/api` يتطلب المصادقة.

## مصادقة API

يضبط المسؤول كلمة مرور الويب من:

```text
Parametres > Configuration > General > Mot de passe API Web
```

القواعد المنفذة:

- الحد الأدنى لكلمة المرور `8` أحرف.
- يخزن `password_hash` داخل قسم `web_access` في `config.json`.
- إذا لم تضبط كلمة المرور، ترجع API حالة `503` ولا تعرض البيانات.
- يرسل العميل كلمة المرور في header:

```http
X-GoldShop-Password: your-api-password
```

- بعد `5` محاولات خاطئة من عنوان عميل خلال `300` ثانية، يرفض النظام
  المحاولات مؤقتا بحالة `429`.

مثال PowerShell محلي:

```powershell
$headers = @{ "X-GoldShop-Password" = "your-api-password" }
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/health" -Headers $headers
```

استخدم HTTPS عند المرور عبر شبكة غير موثوقة، لأن header كلمة المرور لا
يشفره HTTP.

## وضع القراءة والكتابة

API مصممة أساسا للقراءة:

- المسموح عموما: `GET`, `HEAD`, `OPTIONS`.
- المرفوض عموما: `PUT`, `PATCH`, `DELETE` وأي `POST` غير مصرح.
- نقطة الكتابة المصرح بها حاليا:

```text
POST /api/v1/market-price/gold
```

هذه النقطة تحدث سعر الذهب للفئات المختارة بعد التحقق من أن المعادن من نوع
`GOLD` ومن صحة السعر.

## مسارات API

### النظام ولوحة القيادة

| المسار | الوصف |
| --- | --- |
| `GET /api` أو `/api/v1` | كتالوج المسارات والوضع الحالي |
| `GET /api/v1/auth/check` | فحص أن كلمة المرور مقبولة |
| `GET /api/health` أو `/api/v1/health` | صحة الاتصال بقاعدة البيانات |
| `GET /api/v1/dashboard?days=30` | مؤشرات واتجاهات وتنبيهات |

### البيع والمخزون

| المسار | أهم المعاملات |
| --- | --- |
| `GET /api/v1/sales` | `page`, `per_page`, `search`, `debt_status`, `payment_type`, `start_date`, `end_date` |
| `GET /api/v1/sales/<id>` | تفاصيل البيع |
| `GET /api/v1/inventory` | pagination، بحث، حالة، فئة، معدن، موقع، نطاق وزن |
| `GET /api/v1/inventory/<id>` | المنتج |
| `GET /api/v1/inventory/barcode/<barcode>` | المنتج بالباركود |
| `POST /api/v1/market-price/gold` | تحديث سعر الذهب |

حد الصفحة العام في v1 هو `200` سجلا كحد أقصى.

مثال طلب تحديث السعر:

```powershell
$headers = @{
    "X-GoldShop-Password" = "your-api-password"
    "Content-Type" = "application/json"
}
$body = @{
    reference_metal_id = 1
    new_price = 15000
    target_metal_ids = @(1, 2, 10)
    update_currency = $true
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/market-price/gold" -Headers $headers -Body $body
```

### العملاء والموردون والحركات

| المسار | الوصف |
| --- | --- |
| `GET /api/v1/clients` | قائمة العملاء |
| `GET /api/v1/clients/<id>` | العميل |
| `GET /api/v1/clients/<id>/balances` | أرصدة العميل |
| `GET /api/v1/clients/<id>/payments` | دفعات العميل |
| `GET /api/v1/clients/<id>/unpaid-sales` | مبيعاته غير المسددة |
| `GET /api/v1/clients/<id>/sales` | مبيعاته |
| `GET /api/v1/suppliers` | الموردون |
| `GET /api/v1/suppliers/<id>` | المورد |
| `GET /api/v1/suppliers/<id>/balances` | أرصدته |
| `GET /api/v1/suppliers/<id>/history` | تاريخه |
| `GET /api/v1/payments` | تاريخ الدفعات |
| `GET /api/v1/expenses` | المصروفات |
| `GET /api/v1/repairs` و`/<id>` و`/stats` | الإصلاحات والإحصاءات |

### الخزينة والمراجع والتقارير

| المسار | الوصف |
| --- | --- |
| `GET /api/v1/treasury/locations` | مواقع الخزينة |
| `GET /api/v1/treasury/balances` | الأرصدة |
| `GET /api/v1/treasury/transactions` | الحركات |
| `GET /api/v1/references` | مجموعات البيانات المرجعية |
| `GET /api/v1/references/<name>` | مجموعة محددة |
| `GET /api/v1/reports/daily` | التقرير اليومي |
| `GET /api/v1/reports/range` | تقرير فترة |
| `GET /api/v1/reports/monthly` | تقرير شهري |
| `GET /api/v1/search` | بحث موحد |

مجموعات المراجع المسموحة هي:
`categories`, `metal-types`, `product-names`, `storage-locations`,
`currencies`, `treasury-locations`, `expense-categories`,
`invoice-notes`, `black-market-rates`.

## اللغة وCORS

- تدعم الواجهة `ar` و`fr`.
- يمكن تحديدها بـ `?lang=ar` أو `?lang=fr`.
- عند طلب لغة صريح يحفظ cookie باسم `goldshop_lang`.
- CORS لا يفتح إلا للأصول المحددة في `READ_API_ALLOWED_ORIGINS`؛ يمكن
  فصل أكثر من origin بفاصلة.

لا تضع `*` في بيئة فعلية إلا إذا قبلت أن أي صفحة تستطيع طلب API عند امتلاك
كلمة المرور.

## DuckDNS

يوفر القسم العام إعداد:

| الحقل | المعنى |
| --- | --- |
| `enabled` | تفعيل تحديث السجل دوريا |
| `domain` | الاسم بدون أو مع `.duckdns.org` |
| `token` | token الخاص بالحساب |
| `interval_minutes` | من 5 إلى 1440 دقيقة |
| `last_ip`, `last_status`, `last_message`, `last_update_at` | نتيجة آخر محاولة |

السلوك:

- يكتشف IP العام عبر `https://api.ipify.org`.
- يحدث DuckDNS عبر `https://www.duckdns.org/update`.
- يعيد المحاولة تلقائيا للأخطاء المؤقتة ومنها HTTP `503`.
- فشل DuckDNS لا يعني فشل التطبيق أو قاعدة البيانات؛ يعني فقط أن عنوان
  الوصول الديناميكي لم يحدث في تلك المحاولة.

## قائمة أمان مختصرة

1. استخدم كلمة مرور API فريدة وقوية.
2. وفر HTTPS عبر reverse proxy أو VPN قبل أي وصول خارجي.
3. قيد firewall على الشبكات أو الأجهزة المطلوبة.
4. احم `config.json` لأنه يحتوي hash وtoken، واحم `.env` لأنه يحتوي سر DB.
5. لا تعتمد على DuckDNS كآلية حماية؛ هو اسم نطاق فقط.
6. راقب `app.log` وغيّر بيانات الاعتماد الافتراضية قبل التشغيل الفعلي.

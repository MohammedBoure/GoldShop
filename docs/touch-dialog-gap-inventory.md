# Touch Dialog Gap Inventory

هذه الوثيقة هي بداية `TUX-00`: طريقة قابلة للتكرار لجرد حوارات GoldShop
ومعرفة ما ينقصها لتصبح مناسبة لشاشة لمس. الجرد لا يعدل البيانات ولا يفتح
قاعدة البيانات؛ هو تحليل read-only للكود داخل `ui/`.

## الأمر

لإنتاج تقرير JSON:

```powershell
python -m scripts.maintenance.analyze_touch_dialogs ui --repo-root . --format json --output "$env:TEMP\goldshop-touch-dialogs.json"
```

ولإنتاج تقرير Markdown قابل للقراءة:

```powershell
python -m scripts.maintenance.analyze_touch_dialogs ui --repo-root . --format markdown --output "$env:TEMP\goldshop-touch-dialogs.md"
```

لا تحفظ التقارير الناتجة داخل git إلا إذا كانت لا تحتوي إلا على معلومات
تقنية عامة. التقرير الحالي لا يقرأ بيانات العملاء أو الموردين، لكنه يبقى
مخرجا محليا للمراجعة.

## التصنيفات

| التصنيف | المعنى |
| --- | --- |
| `TOUCH_READY` | لم يجد الجرد نقصا واضحا بالاعتماد على heuristics |
| `NEEDS_KEYBOARD` | يوجد إدخال نصي دون أثر واضح لزر `Clavier` أو `VirtualKeyboardDialog` |
| `NEEDS_NUMPAD` | يوجد إدخال رقمي دون أثر واضح لزر `Pavé numérique` أو `VirtualNumpad` |
| `NEEDS_TOUCH_DATE_INPUT` | يوجد إدخال تاريخ/وقت يحتاج مراجعة لمس |
| `NEEDS_LAYOUT_FIX` | الحوار كبير أو يحتوي جدولا/قائمة دون `QScrollArea` واضح |
| `NEEDS_FIXED_FOOTER_REVIEW` | الحوار معقد ويحتاج مراجعة أن أزرار الحفظ/الإلغاء ثابتة |
| `NEEDS_CONFIRMATION` | الحوار يبدو حساسا ماليا/معدنيا أو يحذف/ينشر دون تأكيد واضح |
| `NEEDS_VALIDATION_REVIEW` | يوجد إدخال أو مسار حساس دون validation واضح للمستخدم |

## snapshot حالي

آخر تشغيل محلي للأمر على `ui/` بتاريخ 2026-05-28 أعطى ملخصا غير حساس:

| التصنيف | العدد |
| --- | ---: |
| `NEEDS_LAYOUT_FIX` | 42 |
| `NEEDS_VALIDATION_REVIEW` | 32 |
| `NEEDS_CONFIRMATION` | 30 |
| `NEEDS_NUMPAD` | 20 |
| `NEEDS_KEYBOARD` | 19 |
| `NEEDS_FIXED_FOOTER_REVIEW` | 16 |
| `TOUCH_READY` | 7 |

قرأ الجرد `73` حوارا. هذه الأرقام ليست حكما نهائيا، لكنها ترتيب عملي
للأولوية: ابدأ بالحوارات التي تجمع بين `NEEDS_LAYOUT_FIX` و`NEEDS_NUMPAD`
أو `NEEDS_CONFIRMATION` في مسارات البيع، العملاء، الموردين، المخزون،
والمالية.

## حدود الجرد

الجرد يعتمد على قراءة الكود وليس تشغيل الواجهة. لذلك قد ينتج false positives
في الحالات التي يكون فيها الكيبورد أو التأكيد موروثا من mixin أو helper
لا يظهر بوضوح داخل الكلاس. هذه نتيجة مقبولة في `TUX-00`: المطلوب قائمة
مراجعة عملية، لا حكم نهائي.

## كيف نستخدم التقرير

1. ابدأ بالحوارات التي تحمل أكثر من finding.
2. أعط أولوية لـ POS، login، العملاء، الموردين، المخزون، والمالية.
3. عند تعديل حوار:
   - أضف زر `Clavier` لأي إدخال نصي.
   - أضف زر `Pavé numérique` لأي إدخال رقمي.
   - أضف `QScrollArea` وfooter ثابت للحوارات الكبيرة.
   - أضف validation ورسائل recovery واضحة.
   - أضف confirmation summary لأي عملية حساسة.
4. أعد تشغيل التقرير بعد كل مجموعة تعديلات.

## معيار القبول

لا يعتبر حوار ما جاهزا لشاشة لمس حتى تتحقق النقاط التالية:

- يمكن ملء كل الحقول باللمس فقط.
- لا تختفي أزرار الحفظ والإلغاء داخل scroll.
- الحقول الخاطئة تظهر بوضوح قبل الحفظ.
- العمليات الحساسة تعرض ملخصا قبل الاعتماد.
- الأخطاء تخبر المستخدم ماذا يفعل بعد ذلك.

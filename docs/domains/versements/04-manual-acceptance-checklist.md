## 4. إكمال Versement Produit

### الخطوات

1. افتح منتجًا محجوزًا له versement سابق.
2. أضف دفعة لاحقة تكمل المبلغ أو الوزن المتبقي.
3. أكمل العملية.
4. كرر الضغط على action إنشاء أو عرض facture إن وجد.

### المتوقع

- الدفعة اللاحقة تضاف داخل نفس `ClientVersementPayments`.
- يتم إنشاء facture واحدة فقط عند الاكتمال.
- رقم facture الرسمي `F-*` يظهر بعد الاكتمال.
- لا يتم إنشاء facture ثانية عند تكرار نفس action.
- `linked_sale_id` و `source_versement_id` يكونان متناسقين.

## 5. Paiement بسعر يومه

### الخطوات

1. أنشئ `VERSEMENT_PRODUIT` بسعر gram معين.
2. سجل وزن وقيمة الدفعة الأولى.
3. غيّر سعر gram.
4. أضف دفعة ثانية لاحقة.

### المتوقع

- الدفعة الأولى لا يعاد حساب وزنها بالسعر الجديد.
- الدفعة الثانية تحسب بسعر يومها.
- history يعرض تاريخ كل payment ووزنه.
- عكس أي payment يستعمل الوزن الأصلي لذلك payment.

## 6. Versement Produit لعدة منتجات

### الخطوات

1. اختر منتجين:
   - منتج A: مثلًا `5g` وقيمة `50000`.
   - منتج B: مثلًا `3g` وقيمة `30000`.
2. أنشئ versement موزعًا:
   - `20000` على A.
   - `10000` على B.
3. أضف دفعة لاحقة تكمل B فقط.

### المتوقع

- `ClientVersementItems` يحتفظ بتفاصيل كل منتج وحده.
- B يصبح مكتملًا أو ready حسب سياسة النظام.
- A يبقى له remaining واضح.
- لا يظهر نفس `remaining_weight` للمنتجين.
- Bon de Versement يعرض جدول per item:
  - article.
  - poids total.
  - montant total.
  - paid amount.
  - paid weight.
  - remaining amount.
  - remaining weight.

## 7. Bon de Versement قبل الفوترة

### الخطوات

1. افتح versement غير مكتمل.
2. اطبع Bon de Versement A4.
3. اطبع thermal receipt.

### المتوقع

- الرقم الرئيسي هو `V-*`.
- لا يظهر رقم facture غير موجود.
- لا يظهر id تقني مثل `00321`.
- barcode الخاص بالـ versement يستخدم مرجع versement.
- تفاصيل المنتجات والدفعات واضحة.

## 8. Bon de Versement بعد الفوترة

### الخطوات

1. أكمل versement حتى تنشأ facture.
2. اطبع Bon de Versement مرة أخرى.

### المتوقع

- الرقم الرئيسي يبقى `V-*`.
- يظهر رقم facture `F-*` كمرجع ثانوي فقط.
- لا يتم استبدال رقم versement برقم facture.
- A4 و thermal يعرضان نفس الحقيقة التجارية.

## 9. Facture ناتجة من Versement

### الخطوات

1. افتح facture التي نشأت من versement مكتمل.
2. افتح تفاصيلها.
3. اطبع PDF و thermal.

### المتوقع

- رقم الوثيقة هو `F-*`.
- تظهر المنتجات المرتبطة.
- تظهر الدفعات التي جاءت من versement.
- لا يظهر id تقني بدل الرقم الرسمي.
- تاريخ الطباعة في PDF يتبع سياسة تسليم/تحرير الفاتورة.

## 10. عكس Payment داخل Versement

### الخطوات

1. افتح versement يحتوي على أكثر من payment.
2. افتح dialog عكس payments.
3. اختر payment واحدًا واعكسه.

### المتوقع

- لا يتم حذف payment الأصلي.
- يتم إنشاء correction سالبة واضحة.
- totals و status تتحدث بشكل صحيح.
- لا يتم تسجيل cash refund مباشر من هذا المسار.
- history يعرض العملية الأصلية والتصحيح.

## 11. منع العكس مرتين

### الخطوات

1. اعكس payment.
2. حاول عكس نفس payment مرة ثانية.

### المتوقع

- النظام يمنع العملية الثانية.
- تظهر رسالة واضحة.
- لا تتغير totals مرة ثانية.
- لا تنشأ correction مكررة.

## 12. عكس Payment بعد وجود Facture مرتبطة

### الخطوات

1. افتح versement مكتمل وله facture مرتبطة.
2. حاول عكس payment داخله.

### المتوقع

- النظام لا يسمح بعكس مباشر إن كانت facture تمنع ذلك.
- تظهر regularisation أو رسالة واضحة تشرح السبب.
- لا تظهر رسالة غامضة مثل عدم وجود payments قابلة للعكس إن كان السبب الحقيقي هو linked facture.

## 13. إنشاء Versement Libre

### الخطوات

1. اختر زبونًا.
2. أنشئ versement libre بقيمة مالية.

### المتوقع

- يظهر كوثيقة top-level برقم `V-*`.
- يظهر كرصيد حر متاح للزبون.
- لا ينشئ facture وحده.
- تظهر حركة الصندوق المناسبة.

## 14. استعمال Versement Libre في شراء

### الخطوات

1. أنشئ رصيدًا حرًا للزبون.
2. استخدم جزءًا منه في دفع facture أو versement produit.

### المتوقع

- available balance ينقص مباشرة.
- إذا استعمل الرصيد كاملًا لا يبقى ظاهرًا كرصيد active.
- العملية تظهر في history بشكل يوضح أنها استعملت من `VERSEMENT_LIBRE`.

## 15. عكس استعمال Versement Libre

### الخطوات

1. استعمل رصيدًا حرًا في payment.
2. اعكس ذلك payment.

### المتوقع

- يعود available amount للرصيد الحر.
- history يعرض correction.
- لا يختلط الرصيد الحر مع credit client.

## 16. سحب Versement Libre

### الخطوات

1. افتح versement libre له balance متاح.
2. اسحب الرصيد كاملًا أو جزئيًا.

### المتوقع

- يتم تسجيل أثر السحب.
- إذا أصبح الرصيد صفرًا يختفي من active balances.
- لا يبقى قابلًا للاستخدام مرة أخرى.
- يظهر في audit/history.

## 17. Daily Sales

### الخطوات

1. نفذ عمليات: facture، versement produit، versement libre، payment لاحق.
2. افتح daily sales.
3. جرّب الفلاتر والبحث.

### المتوقع

- `FACTURE` تظهر كfacture.
- `VERSEMENT_PRODUIT` يظهر كversement produit.
- `VERSEMENT_LIBRE` يظهر كرصيد حر.
- `PAIEMENT_VERSEMENT` لا يظهر كوثيقة كبيرة مستقلة بشكل مربك.
- cancelled أو fully reversed لا يظهر كactive.

## 18. البحث والفلاتر والـ Pagination

### الخطوات

1. ابحث برقم `F-*`.
2. ابحث برقم `V-*`.
3. جرّب next/previous في القائمة.

### المتوقع

- البحث بـ `F-*` يرجع facture فقط.
- البحث بـ `V-*` يرجع versement فقط.
- next/previous لا يكرر rows ولا يسقط rows.
- ترتيب العمليات يبقى ثابتًا ومفهومًا.

## 19. الصلاحيات

### الخطوات

1. ادخل بحساب cashier محدود.
2. جرّب البيع وإنشاء versement.
3. جرّب reverse payment وregularisation.
4. ادخل بحساب supervisor/admin وكرر العمليات الحساسة.

### المتوقع

- cashier يملك صلاحيات العمل اليومي فقط.
- reverse payment وregularisation متاحة فقط لمن يملك الصلاحية.
- الأزرار الحساسة مخفية أو معطلة بلا صلاحية.
- direct method calls لا تتجاوز الصلاحيات.

## 20. الطباعة A4 و Thermal

### الخطوات

1. اطبع:
   - facture عادية.
   - facture ناتجة من versement.
   - bon versement produit قبل الفوترة.
   - bon versement produit بعد الفوترة.
   - versement libre.
2. قارن A4 مع thermal.

### المتوقع

- facture تعرض `F-*`.
- versement يعرض `V-*`.
- Bon de Versement بعد facture يعرض `F-*` كمرجع ثانوي.
- لا تظهر أرقام legacy خاطئة.
- barcode صحيح حسب نوع الوثيقة.
- الأرقام الأساسية متطابقة بين A4 و thermal.

## 21. حالات الإلغاء والفشل

### الخطوات

1. افتح dialog دفع ثم ألغ العملية.
2. جرّب مبلغ صفر.
3. جرّب مبلغ أكبر من الباقي.
4. جرّب منتجًا لم يعد متاحًا.
5. جرّب انقطاع أو فشل backend إن أمكن في بيئة اختبار.

### المتوقع

- لا يتم تسجيل نصف عملية.
- لا يتغير المنتج إلى sold بالخطأ.
- لا تنشأ حركة صندوق ناقصة.
- تظهر رسالة مفهومة للمستخدم.
- تبقى البيانات في حالة متناسقة.

## 22. Audit والصندوق

### الخطوات

1. بعد كل سيناريو مالي، افتح cashbox/history.
2. راجع client، currency، amount، type، description.

### المتوقع

- كل دخول وخروج له trace واضح.
- versement libre يظهر كحفظ مال للزبون.
- versement produit يظهر كدفع مرتبط بمنتج.
- عكس payment داخل versement لا يظهر كـ refund مباشر إلا إذا كان المسار هو سحب مستقل مصمم لذلك.

## معيار القبول النهائي

يعتبر مسار البيع و versement جاهزًا مبدئيًا عندما:

- لا توجد facture مزدوجة لنفس versement.
- لا يوجد بيع جزئي يسجل المنتج كـ sold.
- لا يظهر id تقني بدل `F-*` أو `V-*`.
- كل payment يحتفظ بسعر ووزن يومه.
- كل منتج داخل versement متعدد المنتجات يحتفظ بباقيه الخاص.
- كل reverse يترك correction في history ولا يحذف الأصل.
- daily sales وClient history يعرضان نفس الحقيقة التجارية.
- الصلاحيات تمنع العمليات الحساسة من الحسابات غير المخولة.
- A4 و thermal متطابقان في الأرقام الأساسية.

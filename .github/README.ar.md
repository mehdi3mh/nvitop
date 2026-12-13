<div dir="rtl">

**العربية** | [English](README.md)

# حارس محطة العمل (Workstation Guardian)

نسخة معدّلة (fork) من [nvitop](https://github.com/XuehaiPan/nvitop) تضيف مظهراً داكناً بطابع
«العمليات السيبرانية» ومؤشراً حياً لمستوى التهديد إلى مراقبة بطاقات الرسوميات (GPU). تأتي بشكلين:

- **في الطرفية** عبر <code dir="ltr">nvitop --cyber</code>: شاشة المراقبة الخاصة بـ nvitop، بإطارات عريضة وترويسة تعرض مستوى التهديد.
- **على سطح المكتب** عبر <code dir="ltr">guardian_tk.py</code>: نافذة خفيفة (Tkinter) لا تحتاج إلى طرفية ولا إلى متصفح.

كلاهما يقرأ بيانات GPU عبر واجهة NVML الخاصة بـ nvitop نفسه. كل ما عدا ذلك في nvitop يعمل كما هو،
وتوثيقه الأصلي موجود في [<code dir="ltr">README.md</code>](../README.md).

## التثبيت

يتطلب بطاقة NVIDIA مع تعريفها مثبتاً، و Python 3.8 أو أحدث.

</div>

```bash
git clone https://github.com/mehdi3mh/nvitop.git guardian-nvitop
cd guardian-nvitop
python3 -m venv venv
venv/bin/pip install -e .
```

<div dir="rtl">

تحتاج نافذة سطح المكتب أيضاً إلى Tkinter. على Debian أو Ubuntu، إن لم تكن مثبتة:

</div>

```bash
sudo apt install python3-tk
```

<div dir="rtl">

## الطرفية: <code dir="ltr">nvitop --cyber</code>

</div>

```bash
venv/bin/nvitop --cyber
```

```text
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ WORKSTATION GUARDIAN // CYBER-OPS    Driver: 580.196.07    THREAT: ELEVATED ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━┫
┃ GPU  Name        Persistence-M┃ Bus-Id        Disp.A ┃ Volatile Uncorr. ECC ┃
┃ Fan  Temp  Perf  Pwr:Usage/Cap┃         Memory-Usage ┃ GPU-Util  Compute M. ┃
┣━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╋━━━━━━━━━━━━━━━━━━━━━━╋━━━━━━━━━━━━━━━━━━━━━━┫
│   0  RTX A4000            Off │ 00000000:2D:00.0  On │                  N/A │
│ 70%   87C   P2    124W / 140W │   6076MiB / 16376MiB │     99%      Default │
╘═══════════════════════════════╧══════════════════════╧══════════════════════╛
```

<div dir="rtl">

- يعمل مع جميع أوضاع العرض في nvitop: <code dir="ltr">-m auto</code> و <code dir="ltr">-m full</code> و <code dir="ltr">-m compact</code>.
- في وضع المراقبة يُحدَّث مستوى التهديد مع كل تحديث للشاشة.
- لجعله الوضع الافتراضي، اضبط المتغير <code dir="ltr">NVITOP_MONITOR_MODE=cyber</code>.
- بدون <code dir="ltr">--cyber</code> يبدو nvitop ويعمل تماماً كالنسخة الأصلية.

## نافذة سطح المكتب: <code dir="ltr">guardian_tk.py</code>

</div>

```bash
venv/bin/python guardian_tk.py
```

<div dir="rtl">

تتحدّث النافذة كل ثانية. يتيح شريط التبويبات في الأعلى التنقل بين أربعة عروض؛ انقر على التبويب
أو اضغط رقمه.

**1 نظرة عامة (Overview):** أشرطة لكل بطاقة GPU (حِمل المعالج، وذاكرة VRAM، ودرجة الحرارة،
والطاقة، والمروحة) مع رسم بياني لآخر دقيقتين، وأشرطة لمعالج الجهاز وذاكرته، ومراقب العمليات النشطة.

![تبويب نظرة عامة](assets/guardian-overview.png)

**2 الموارد (Resources):** رسوم بيانية متحركة لآخر 60 ثانية على طريقة مراقب النظام في GNOME،
لبطاقة GPU، ولكل نواة من نوى المعالج، وللذاكرة والتبديل، وللشبكة، وللقرص. يتبع المقياس البيانات:
معالج يعمل تحت 20% يُرسم على محور من 0 إلى 25%، ولا يصل المحور إلى 100% إلا إذا ارتفع الحِمل.

![تبويب الموارد](assets/guardian-resources.png)

*قراءات GPU والجهاز في الصورتين حقيقية، أما قائمة العمليات فهي أمثلة توضيحية.*

**3 العمليات (Processes):** قائمة كاملة بعمليات GPU.

**4 أنظمة الملفات (File Systems):** كل قرص مركّب مع حجمه، والمساحة الحرة والمستخدمة، وشريط الاستخدام.

تضع قوائم العمليات شارة على كل عملية GPU:

| الشارة | متى تظهر |
|--------|----------|
| <code dir="ltr">[HIGH-VRAM]</code> | العملية تستخدم 8 GiB من VRAM أو أكثر |
| <code dir="ltr">[COMPUTE-HEAVY]</code> | استخدامها لوحدات SM في GPU يبلغ 75% أو أكثر |
| <code dir="ltr">[DAEMON]</code> | تعمل بصلاحيات <code dir="ltr">root</code> أو <code dir="ltr">gdm</code>، أو هي خادم X |

تبقى النافذة فوق النوافذ الأخرى بشكل افتراضي.

| المفتاح | الوظيفة |
|---------|---------|
| <code dir="ltr">1</code>–<code dir="ltr">4</code> | التبديل بين العروض |
| <code dir="ltr">Q</code> | إغلاق |
| <code dir="ltr">R</code> | تحديث فوري |
| <code dir="ltr">T</code> | إيقاف أو تشغيل البقاء فوق النوافذ الأخرى |

### إضافتها إلى قائمة التطبيقات

أنشئ الملف <code dir="ltr">&#126;/.local/share/applications/guardian.desktop</code>، واستبدل <code dir="ltr">/path/to/guardian-nvitop</code>
بالمجلد الذي نسخت المشروع إليه. ملفات سطح المكتب لا تفهم <code dir="ltr">&#126;</code> ولا <code dir="ltr">$HOME</code>، لذا استخدم المسار الكامل.

</div>

```ini
[Desktop Entry]
Type=Application
Name=Workstation Guardian
Comment=Cyber-Ops GPU monitor
Exec=/path/to/guardian-nvitop/venv/bin/python /path/to/guardian-nvitop/guardian_tk.py
Path=/path/to/guardian-nvitop
Icon=utilities-system-monitor
Terminal=false
Categories=System;Monitor;
```

<div dir="rtl">

### فتحها تلقائياً عند تسجيل الدخول

انسخ الملف نفسه إلى مجلد التشغيل التلقائي:

</div>

```bash
mkdir -p ~/.config/autostart
cp ~/.local/share/applications/guardian.desktop ~/.config/autostart/
```

<div dir="rtl">

لإيقاف فتحها عند تسجيل الدخول، احذف <code dir="ltr">&#126;/.config/autostart/guardian.desktop</code>.

## مستوى التهديد

تحصل كل بطاقة GPU على نقاط بحسب قراءاتها الحالية:

| القراءة | نقطة واحدة | نقطتان |
|---------|------------|--------|
| درجة الحرارة | أعلى من 75 °C | أعلى من 90 °C |
| استخدام GPU | أعلى من 75% | أعلى من 90% |
| الذاكرة المستخدمة | أعلى من 80% | أعلى من 95% |

البطاقة صاحبة أعلى عدد من النقاط تحدد المستوى: **NOMINAL** (طبيعي، 0–1 نقطة)، أو **ELEVATED**
(مرتفع، 2–3)، أو **CRITICAL** (حرج، 4 فأكثر). الحدود موجودة في الدالة <code dir="ltr">calculate_threat_level()</code>
في [<code dir="ltr">nvitop/tui/library/cyber_ops_theme.py</code>](../nvitop/tui/library/cyber_ops_theme.py) للطرفية،
وفي الدالة <code dir="ltr">threat_level()</code> في [<code dir="ltr">guardian_tk.py</code>](../guardian_tk.py) لنافذة سطح المكتب.

## مواكبة تحديثات nvitop

</div>

```bash
git remote add upstream https://github.com/XuehaiPan/nvitop.git   # مرة واحدة فقط
git pull upstream main
```

<div dir="rtl">

## الترخيص

نفس ترخيص nvitop: واجهة <code dir="ltr">nvitop</code> البرمجية تحت رخصة Apache 2.0 ([<code dir="ltr">LICENSE</code>](../LICENSE))، وواجهة
سطر الأوامر والطرفية تحت رخصة GNU GPL v3 ([<code dir="ltr">COPYING</code>](../COPYING)).

</div>

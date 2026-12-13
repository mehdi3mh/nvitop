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

### تطبيق سطح المكتب من حزمة <code dir="ltr">.deb</code> (‏Ubuntu 22.04 أو أحدث)

حمّل الملف <code dir="ltr">workstation-guardian_&lt;version&gt;_all.deb</code> من [صفحة الإصدارات](https://github.com/mehdi3mh/nvitop/releases) ثم ثبّته:

</div>

```bash
sudo apt install ./workstation-guardian_*_all.deb
```

<div dir="rtl">

بعدها افتح **Workstation Guardian** من قائمة التطبيقات، أو نفّذ <code dir="ltr">workstation-guardian</code>. يحتاج إلى تعريف NVIDIA؛
وتثبّت <code dir="ltr">apt</code> الباقي (<code dir="ltr">python3-tk</code> و <code dir="ltr">python3-psutil</code>)، أما nvitop و <code dir="ltr">pynvml</code> من NVIDIA فهما داخل الحزمة.
لإزالته: <code dir="ltr">sudo apt remove workstation-guardian</code>.

### من الكود المصدري

يتطلب بطاقة NVIDIA مع تعريفها مثبتاً، و Python 3.8 أو أحدث. هذه الطريقة تعطيك أيضاً نسخة الطرفية <code dir="ltr">nvitop --cyber</code>.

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
workstation-guardian            # بعد التثبيت من حزمة .deb
venv/bin/python guardian_tk.py  # من الكود المصدري
```

<div dir="rtl">

تتحدّث النافذة كل ثانية. يتيح شريط التبويبات في الأعلى التنقل بين ستة عروض؛ انقر على التبويب
أو اضغط رقمه. فوق التبويبات شريط حالة يبيّن بنظرة واحدة هل يعمل ROS 2 وGazebo، وكم بيئة Python
تعمل فيها عملية الآن؛ انقر عليه للانتقال إلى التفاصيل.

**1 نظرة عامة (Overview):** أشرطة مقسّمة لكل بطاقة GPU (حِمل المعالج، وذاكرة VRAM، ودرجة الحرارة،
والطاقة، والمروحة)، لكل منها لونها الخاص (الحرارة من البرتقالي إلى الأحمر)، مع رسم بياني لآخر دقيقتين، وأشرطة لمعالج الجهاز وذاكرته، ومراقب العمليات النشطة.

![تبويب نظرة عامة](assets/guardian-overview.png)

**2 الموارد (Resources):** رسوم بيانية متحركة لآخر 60 ثانية على طريقة مراقب النظام في GNOME،
لبطاقة GPU، ولكل نواة من نوى المعالج، وللذاكرة والتبديل، وللشبكة، وللقرص. يتبع المقياس البيانات:
معالج يعمل تحت 20% يُرسم على محور من 0 إلى 25%، ولا يصل المحور إلى 100% إلا إذا ارتفع الحِمل.

![تبويب الموارد](assets/guardian-resources.png)

*قراءات GPU والجهاز في الصورتين حقيقية، أما قائمة العمليات فهي أمثلة توضيحية.*

**3 العمليات (Processes):** قائمة كاملة بعمليات GPU.

**4 البيئات (Environments):** كل بيئات Python على الجهاز مجمّعة حسب النوع: نسخ Python في النظام،
وبيئة conda الأساسية وبيئاتها، وشجرات Python الخاصة بـ ROS 2 في <code dir="ltr">/opt/ros</code>، ونسخ pyenv،
والبيئات الافتراضية في مجلدك الرئيسي وفي <code dir="ltr">/opt</code>، وأدوات uv وتطبيقات pipx. النقطة الخضراء تعني أن
عملية تعمل من تلك البيئة الآن. اختر بيئة لترى مفسّرها ومجلدات الحزم وأمر تفعيلها، وكل حزمة مثبّتة
مع نسختها ومصدرها (pip أو conda أو ROS أو النظام أو <code dir="ltr">&#126;/.local</code>)، والعمليات التي تعمل منها.
اكتب في مربع البحث، أو اضغط <code dir="ltr">/</code>، للبحث في الحزم. تُقرأ الحزم من بيانات البيئة نفسها، فلا يُشغَّل فيها شيء.

**5 الروبوتات (Robotics):** توزيعات ROS 2 في <code dir="ltr">/opt/ros</code> مع نسخ <code dir="ltr">rclcpp</code> و<code dir="ltr">rclpy</code>،
وعدد الحزم، ونسخة Python، وهل جسر ROS–Gazebo مثبّت؛ وإصدارات Gazebo المثبّتة عبر apt؛ وما يعمل الآن:
خوادم Gazebo وواجهاته مع ملف العالم، وعُقد ROS 2 وأوامر <code dir="ltr">ros2 run</code> و<code dir="ltr">ros2 launch</code>، مع الحزمة
والتوزيعة و<code dir="ltr">ROS_DOMAIN_ID</code> وتطبيق RMW واستهلاك المعالج والذاكرة ومدة التشغيل لكل منها، مقروءة من العملية نفسها.

**6 أنظمة الملفات (File Systems):** كل قرص مركّب مع حجمه، والمساحة الحرة والمستخدمة، وشريط الاستخدام.

تضع قوائم العمليات شارة على كل عملية GPU:

| الشارة | متى تظهر |
|--------|----------|
| <code dir="ltr">[HIGH-VRAM]</code> | العملية تستخدم 8 GiB من VRAM أو أكثر |
| <code dir="ltr">[COMPUTE-HEAVY]</code> | استخدامها لوحدات SM في GPU يبلغ 75% أو أكثر |
| <code dir="ltr">[DAEMON]</code> | تعمل بصلاحيات <code dir="ltr">root</code> أو <code dir="ltr">gdm</code>، أو هي خادم X |

تبقى النافذة فوق النوافذ الأخرى بشكل افتراضي.

**التنبيهات.** يظهر إشعار على سطح المكتب عندما تبلغ حرارة بطاقة GPU ‏85 °C، أو تمتلئ ذاكرتها بنسبة 95%،
أو يتوقف خادم Gazebo عمل 10 ثوانٍ على الأقل. يظهر كل تنبيه مرة واحدة، ولا يعود إلا بعد أن تنخفض القراءة
(تحت 80 °C، أو تحت 90% للذاكرة)، فلا تتكرر الإشعارات إذا بقيت القيمة قرب الحد. اضغط <code dir="ltr">N</code> لإيقاف التنبيهات أو تشغيلها؛
والحدود في أعلى الصنف <code dir="ltr">Alerts</code> في [<code dir="ltr">guardian_alerts.py</code>](../guardian_alerts.py).

| المفتاح | الوظيفة |
|---------|---------|
| <code dir="ltr">1</code>–<code dir="ltr">6</code> | التبديل بين العروض |
| <code dir="ltr">/</code> | البحث في حزم البيئة المختارة |
| <code dir="ltr">Esc</code> | الخروج من مربع البحث |
| <code dir="ltr">E</code> | إعادة البحث عن بيئات Python |
| <code dir="ltr">N</code> | إيقاف تنبيهات سطح المكتب أو تشغيلها |
| <code dir="ltr">Q</code> | إغلاق |
| <code dir="ltr">R</code> | تحديث فوري |
| <code dir="ltr">T</code> | إيقاف أو تشغيل البقاء فوق النوافذ الأخرى |

### إضافتها إلى قائمة التطبيقات (عند التثبيت من الكود)

حزمة <code dir="ltr">.deb</code> تفعل ذلك تلقائياً. أما من الكود المصدري، فأنشئ الملف <code dir="ltr">&#126;/.local/share/applications/guardian.desktop</code>، واستبدل <code dir="ltr">/path/to/guardian-nvitop</code>
بالمجلد الذي نسخت المشروع إليه. ملفات سطح المكتب لا تفهم <code dir="ltr">&#126;</code> ولا <code dir="ltr">$HOME</code>، لذا استخدم المسار الكامل.

</div>

```ini
[Desktop Entry]
Type=Application
Name=Workstation Guardian
Comment=Cyber-Ops GPU monitor
Exec=/path/to/guardian-nvitop/venv/bin/python /path/to/guardian-nvitop/guardian_tk.py
Path=/path/to/guardian-nvitop
Icon=workstation-guardian
Terminal=false
Categories=System;Monitor;
StartupWMClass=Workstationguardian
```

<div dir="rtl">

السطران <code dir="ltr">Icon</code> و <code dir="ltr">StartupWMClass</code> يعطيانها أيقونتها الخاصة في الدوك. أما الأيقونة نفسها فانسخ
[<code dir="ltr">assets/guardian.svg</code>](../assets/guardian.svg) إلى <code dir="ltr">&#126;/.local/share/icons/hicolor/scalable/apps/workstation-guardian.svg</code>.

### فتحها تلقائياً عند تسجيل الدخول

انسخ الملف إلى مجلد التشغيل التلقائي؛ وإذا ثبّتها من حزمة <code dir="ltr">.deb</code> فانسخ <code dir="ltr">/usr/share/applications/workstation-guardian.desktop</code> بدلاً منه:

</div>

```bash
mkdir -p ~/.config/autostart
cp ~/.local/share/applications/guardian.desktop ~/.config/autostart/
```

<div dir="rtl">

لإيقاف فتحها عند تسجيل الدخول، احذف النسخة من <code dir="ltr">&#126;/.config/autostart/</code>.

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

## التطوير

</div>

```bash
venv/bin/pip install pytest
venv/bin/python -m pytest tests/guardian      # اختبارات الاكتشاف والتنبيهات، لا تحتاج GPU
packaging/build-deb.sh                        # يبني dist/workstation-guardian_1.0.0_all.deb
VERSION=1.1.0 packaging/build-deb.sh          # إصدار آخر
```

<div dir="rtl">

يشغّل [<code dir="ltr">guardian.yaml</code>](workflows/guardian.yaml) الاختبارات ويبني حزمة <code dir="ltr">.deb</code> مع كل push يمسّ التطبيق.
ودفع tag يبدأ بـ <code dir="ltr">guardian-v</code> ينشر أيضاً إصداراً على GitHub مع الحزمة:

</div>

```bash
git tag -a guardian-v1.1.0 -m "Workstation Guardian 1.1.0"
git push origin guardian-v1.1.0
```

<div dir="rtl">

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

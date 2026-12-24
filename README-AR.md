# waleed-vone-mcp

**اللغة:** [English](README.md) | العربية

خادم **بروتوكول نموذج اللغة (MCP)** خفيف يمنح المساعدات الذكية وصولاً للقراءة فقط
إلى بيانات المراقبة والتقارير من خادم **Veeam ONE** عبر واجهة REST الأصلية الخاصة به.
بدون حاويات (containers)، وبدون أي بيانات اعتماد داخل الكود.

المشروع المرافق: [waleed-vbr-mcp](https://github.com/xWaLeEdOoOx/waleed-vbr-mcp)
(يغطي مهام وجلسات Veeam Backup & Replication).

## لماذا

يأتي Veeam ONE 13 مع مرجع REST API رسمي، لكن معظم الأدوات المجتمعة حوله ضعيفة.
هذا الخادم يتكون من نحو 250 سطر من Python بسيط الاعتماديات يتحدث مباشرةً مع
الواجهة الموثقة (`https://<one-server>:1239/api/v2.4/...`، مصادقة Bearer عبر
`POST /api/token`)، حتى تكون أنت مالك للواجهة بأكملها وتتمكن من تدقيق كل سطر.

## الأدوات

| الأداة | نقطة النهاية | الغرض |
|---|---|---|
| `vone_connection_test` | `/alarms/triggeredAlarms?Limit=1` | التحقق من الاتصال وبيانات الاعتماد (يعمل مع أي دور) |
| `vone_triggered_alarms` | `/alarms/triggeredAlarms` | التنبيهات النشطة حالياً مع الخطورة والكائن والتكرار |
| `vone_data_collection_status` | `/dataCollection/status` | حالة جمع بيانات المراقبة |
| `vone_vm_backup_jobs` | `/vbrJobs/vmBackupJobs` | مهام نسخ VM كما يراقبها Veeam ONE |
| `vone_vsphere_vms` | `/vSphere/vms` | أجهزة VM المرصودة في بنية vSphere |
| `vone_license_usage` | `/license/currentUsage` | استخدام الترخيص (**يتطلب دور Administrator**) |
| `vone_business_categories` | `/businessview/categories` | فئات العرض التجاري (مستويات SLA، الأقسام) |
| `vone_business_group` | `/businessview/groups/{id}` | أعضاء مجموعة عرض تجارية واحدة |
| `vone_vsphere_hosts` | `/vSphere/hosts` | خوادم ESXi مع حالتها ومستشعراتها |
| `vone_vsphere_datastores` | `/vSphere/datastores` | سعة وحالة مستودعات البيانات |
| `vone_vsphere_host_clusters` | `/vSphere/hostClusters` | عقد الخوادم |
| `vone_object_relations` | `/vSphere/objectRelations/{id}` | تتبع التبعيات لتحليل السبب الجذري |
| `vone_vbr_backup_servers` | `/vbr/backupServers` | خوادم VBR المرصودة |
| `vone_vbr_repositories` | `/vbr/repositories` | مستودعات النسخ عبر المنظومة |
| `vone_vbr_proxies` | `/vbr/backupProxies` | بروكسي النسخ |
| `vone_protected_vms` | `/protectedData/virtualMachines` | حالة حماية النسخ لكل VM |
| `vone_vm_backups` | `/protectedData/virtualMachines/backups` | سجل نسخ كل VM |
| `vone_cloud_vms` | `/publicCloud/cloudVms` | أجهزة VM السحابية (Azure/AWS) |
| `vone_cloud_file_shares` | `/publicCloud/cloudFileShares` | مشاركات الملفات السحابية |
| `vone_cloud_databases` | `/publicCloud/cloudDatabases` | قواعد البيانات السحابية |

جميع الأدوات **للقراءة فقط** بحكم التصميم. دور `Veeam ONE Read-Only User` يكفي
لكل شيء عدا `vone_license_usage`.

> ملاحظة: واجهتا `About` و`Licensing` في REST مقصورَتان على دور
> Veeam ONE Administrator، لذلك يختبر اتصال الخادم عبر مجموعة التنبيهات.

## الإعداد

```bash
git clone https://github.com/xWaLeEdOoOx/waleed-vone-mcp.git
cd waleed-vone-mcp
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env   # ثم عدّل: المضيف، المستخدم، كلمة المرور
```

المتطلبات على جانب Veeam ONE:

1. تركيب مكوّن Web Services مع تفعيل REST API (المنفذ 1239 افتراضياً).
2. حساب في Veeam ONE — دور `Veeam ONE Read-Only User` يكفي لكل الأدوات عدا
   `vone_license_usage`. استخدم حساباً **مخصصاً**: يحذّر Veeam ONE من أن
   الجلسات المتزامنة بنفس بيانات الاعتماد قد تتداخل مع بعضها.
3. السماح في جدار الحماية للاتصال بمنفذ 1239 من مضيف MCP.
4. إذا كان الخادم يستخدم شهادة موقعة ذاتياً، اضبط `VONE_VERIFY_TLS=false`.

### اختيار إصدار API

اضبط `VONE_API_VERSION` حسب إصدار Veeam ONE لديك:

| Veeam ONE | إصدار API |
|---|---|
| 13.2+ | 2.4 |
| 13.1 | 2.3 |
| 13.0 | 2.2 |

عند الشك، ابدأ بالإصدار المطابق لإصدارك؛ أي عدم تطابق يعطي
`UnsupportedApiVersion` (400) مع ما يدعمه الخادم.

## إعداد عميل MCP (stdio)

```json
{
  "mcpServers": {
    "veone": {
      "command": "/path/to/waleed-vone-mcp/.venv/bin/vone-mcp",
      "env": {
        "VONE_HOST": "one-srv.example.com",
        "VONE_PORT": "1239",
        "VONE_USER": "vone-ro",
        "VONE_PASSWORD": "***",
        "VONE_VERIFY_TLS": "true",
        "VONE_API_VERSION": "2.4"
      }
    }
  }
}
```

أو تشغيله مباشرةً: `python -m vone_mcp.server`.

### نقل Streamable HTTP

بدلاً من stdio، يمكن للخادم تقديم Streamable HTTP على `http://HOST:PORT/mcp`:

```bash
MCP_TRANSPORT=http MCP_HOST=127.0.0.1 MCP_PORT=8802 .venv/bin/vone-mcp
```

نقطة HTTP **لا تحتوي على مصادقة** — أبقها على loopback أو ضعها خلف وسيط بروكسي
يضيف المصادقة. المنفذ الافتراضي 8802 (و8801 في مشروع VBR المرافق) بحيث يمكن
تشغيلهما جنباً إلى جنب.

لـ MetaMCP: سجّل هذا الأمر إلى جانب خادم VBR، ثم اعرض نقطة MetaMCP المجمّعة
لعملائك كالمعتاد.

## ملاحظات أمنية

- بيانات الاعتماد تأتي **فقط** من متغيرات البيئة / `.env` (وملف `.env` مستثنى من git).
- يتم الاحتفاظ بالرموز (tokens) في الذاكرة فقط، وتحديثها عند انتهاء صلاحيتها، وعدم تسجيلها أبداً.
- الخادم تنفيذ طلبات GET فقط — لا يستطيع حل التنبيهات أو بدء/إيقاف جمع البيانات أو أي تغيير.

## الترخيص

MIT

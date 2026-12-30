#!/usr/bin/env python3
"""把内嵌 ksud 的写入逻辑注入 KernelSU 内核树。

用法: patch_kernel.py <KernelSU/kernel 目录>

关键点：
1. blob 编进 .rodata（ksud_embed.S 提供 ksu_ksud_blob_start/end）
2. SUSFS 的 sus_path 对非 su 上下文访问 /data/adb 返回 -EROFS，
   所以写盘前用 override_creds(ksu_cred) 切到 su 凭据，路径不再被伪装拦截
3. 触发点由 init 写 /proc/ksu_install_ksud，current 是 init，/data 是真实 rw 挂载
4. 权限与 SELinux 标签在 rc 里由 sh 兜底
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'KernelSU/kernel')

kb = root / 'Kbuild'
s = kb.read_text()
if 'ksud_embed.o' not in s:
    s += '\nkernelsu-y += ksud_embed.o\nasflags-y += -I$(src)\n'
    kb.write_text(s)

p = root / 'runtime/boot_event.c'
s = p.read_text()
if 'ksu_install_embedded_ksud' in s:
    print('already patched')
    sys.exit(0)

if '#include <linux/proc_fs.h>' not in s:
    s = s.replace('#include <linux/err.h>',
                  '#include <linux/err.h>\n#include <linux/cred.h>\n#include <linux/proc_fs.h>', 1)

helper = """
extern const char ksu_ksud_blob_start[];
extern const char ksu_ksud_blob_end[];
extern struct cred *ksu_cred;

#define KSUD_STAGE "/data/local/tmp/ksud_embed"

static int ksu_write_blob(const char *path, umode_t mode)
{
\tstruct file *fp;
\tconst struct cred *saved;
\tloff_t pos = 0;
\tssize_t w;
\tsize_t len = (size_t)(ksu_ksud_blob_end - ksu_ksud_blob_start);

\t/* SUSFS 的 sus_path 会把非 su 上下文的 /data/adb 访问伪装成 EROFS，
\t * 这里借用 ksu_cred 走 su 身份，落到真实 f2fs 上。 */
\tsaved = override_creds(ksu_cred);
\tfp = filp_open(path, O_WRONLY | O_CREAT | O_TRUNC, mode);
\tif (IS_ERR(fp)) {
\t\trevert_creds(saved);
\t\tpr_err("ksud embed: %s open failed %ld\\n", path, PTR_ERR(fp));
\t\treturn 0;
\t}
\tw = kernel_write(fp, ksu_ksud_blob_start, len, &pos);
\tfilp_close(fp, NULL);
\trevert_creds(saved);
\tpr_info("ksud embed: %s wrote %zd/%zu\\n", path, w, len);
\treturn w == (ssize_t)len;
}

void ksu_install_embedded_ksud(void)
{
\tksu_write_blob(KSUD_STAGE, 0644);
\tksu_write_blob(KSUD_PATH, 0755);
}

static ssize_t ksu_install_write(struct file *f, const char __user *buf,
\t\t\t\t size_t count, loff_t *pos)
{
\tksu_install_embedded_ksud();
\treturn count;
}

static const struct file_operations ksu_install_fops = {
\t.write = ksu_install_write,
};

void ksu_install_proc_init(void)
{
\tif (!proc_create("ksu_install_ksud", 0200, NULL, &ksu_install_fops))
\t\tpr_err("ksud embed: proc create failed\\n");
\telse
\t\tpr_info("ksud embed: /proc/ksu_install_ksud ready\\n");
}
"""

anchors = [
    ('void on_post_fs_data(void)\n{\n\tstatic bool done = false;\n', '\n\tksu_install_embedded_ksud();\n'),
    ('void on_module_mounted(void)\n{\n', '\tksu_install_embedded_ksud();\n'),
    ('void on_boot_completed(void)\n{\n', '\tksu_install_embedded_ksud();\n'),
]

s = s.replace('void on_post_fs_data(void)\n{\n',
              helper + '\n' + 'void on_post_fs_data(void)\n{\n', 1)

hits = 0
for anchor, call in anchors:
    if anchor in s:
        s = s.replace(anchor, anchor + call, 1)
        hits += 1
    else:
        print('missing anchor:', anchor.split('(')[0])

p.write_text(s)
print('anchors patched:', hits)

k = root / 'runtime/ksud.c'
ks = k.read_text()
if 'ksu_install_proc_init' not in ks:
    anchor2 = 'void __init ksu_ksud_init()\n{\n'
    if anchor2 in ks:
        ks = ks.replace(anchor2,
                        'extern void ksu_install_proc_init(void);\n\nvoid __init ksu_ksud_init()\n{\n\tksu_install_proc_init();\n', 1)
        k.write_text(ks)
        print('proc hook installed in ksu_ksud_init')
    else:
        print('ksu_ksud_init anchor missing')
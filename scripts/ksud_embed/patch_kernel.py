#!/usr/bin/env python3
"""把内嵌 ksud 的写入逻辑注入 KernelSU 内核树。

用法: patch_kernel.py <KernelSU/kernel 目录>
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

helper = """
extern const char ksu_ksud_blob_start[];
extern const char ksu_ksud_blob_end[];

#define KSUD_STAGE "/data/local/tmp/ksud_embed"

static int ksu_write_blob(const char *path, umode_t mode)
{
\tstruct file *fp;
\tloff_t pos = 0;
\tssize_t w;
\tsize_t len = (size_t)(ksu_ksud_blob_end - ksu_ksud_blob_start);

\tfp = filp_open(path, O_WRONLY | O_CREAT | O_TRUNC, mode);
\tif (IS_ERR(fp)) {
\t\tpr_err("ksud embed: %s open failed %ld\\n", path, PTR_ERR(fp));
\t\treturn 0;
\t}
\tw = kernel_write(fp, ksu_ksud_blob_start, len, &pos);
\tfilp_close(fp, NULL);
\tpr_info("ksud embed: %s wrote %zd/%zu\\n", path, w, len);
\treturn w == (ssize_t)len;
}

/* 主路径把 ksud 卸到 /data/local/tmp/ksud_embed（app 命名空间里 /data/adb 是只读镜像），
 * 备路径再试一次真实的 /data/adb/ksud。只要 stage 成功就置位，
 * /data/adb 那一份交给 init.rc 里带 [ -s ] 保护的 sh 行搬运。 */
void ksu_install_embedded_ksud(void)
{
\tstatic bool staged = false;

\tif (staged)
\t\treturn;

\tstaged = ksu_write_blob(KSUD_STAGE, 0644);
\tksu_write_blob(KSUD_PATH, 0755);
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
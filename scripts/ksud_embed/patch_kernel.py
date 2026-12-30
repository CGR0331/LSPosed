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

/* 把编进内核 .rodata 的 ksud 挪到 /data/local/tmp/ksud_embed。
 * app/zygote 命名空间里 /data/adb 被挂成只读镜像（-EROFS），但 /data/local/tmp 是真实可写。
 * 真正的 /data/adb/ksud 由 init.rc 注入的 sh 行在 post-fs-data 阶段搬过去。 */
#define KSUD_STAGE "/data/local/tmp/ksud_embed"

void ksu_install_embedded_ksud(void)
{
	static bool installed = false;
	struct file *fp;
	loff_t pos = 0;
	ssize_t w;
	size_t len = (size_t)(ksu_ksud_blob_end - ksu_ksud_blob_start);

	if (installed)
		return;

	fp = filp_open(KSUD_STAGE, O_WRONLY | O_CREAT | O_TRUNC, 0644);
	if (IS_ERR(fp)) {
		pr_err("ksud embed: open failed %ld\\n", PTR_ERR(fp));
		return;
	}
	w = kernel_write(fp, ksu_ksud_blob_start, len, &pos);
	filp_close(fp, NULL);
	pr_info("ksud embed: wrote %zd/%zu\\n", w, len);
	if (w == (ssize_t)len)
		installed = true;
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

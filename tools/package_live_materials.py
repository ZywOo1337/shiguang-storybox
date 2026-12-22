"""Bundle the completed local report, deck and real sample without credentials."""
from pathlib import Path
import json
import zipfile

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent


def main():
    files = {
        WORKSPACE / '拾光故事匣_课程设计源码与材料.zip': '源码/拾光故事匣_课程设计源码与材料.zip',
        WORKSPACE / '报告材料/拾光故事匣课程设计报告_详细论证版.docx': '报告/拾光故事匣课程设计报告_详细论证版.docx',
        WORKSPACE / '汇报材料/拾光故事匣_课程设计答辩_指定模板版.pptx': '汇报/拾光故事匣_课程设计答辩_指定模板版.pptx',
        WORKSPACE / '汇报材料/汇报讲稿_指定模板版.md': '汇报/汇报讲稿_指定模板版.md',
        WORKSPACE / '报告材料/总体流程图/拾光故事匣系统总体流程图.vsdx': '报告/拾光故事匣系统总体流程图.vsdx',
        ROOT / 'docs/rename_notes_20261102.md': '更名说明.md',
        ROOT / 'docs/ui_revision_20261102.md': '网页界面更新说明.md',
        ROOT / 'docs/motion_revision_20261102.md': '网页动效更新说明.md',
        ROOT / 'docs/top_navigation_20261103.md': '顶部导航更新说明.md',
        ROOT / 'outputs/renamed-20261102/拾光故事匣_真实样本绘本.pdf': '真实绘本样例/拾光故事匣_真实样本绘本.pdf',
    }
    sample = ROOT / 'outputs/live-acceptance-20261024'
    for name in ('book.mp3', 'book.mp4', 'acceptance-status.json', 'asset-verification.json'):
        files[sample / name] = '真实绘本样例/' + name
    if any(not path.is_file() for path in files):
        raise SystemExit('材料尚未齐备，未创建压缩包。')
    readme = '''# 拾光故事匣 API接入与实测材料

2026年11月2日更名整合。应用1.2.1，导出器e4，真实在线样本日期为2026年10月24日。

报告采用最新详细论证版，当前Word渲染48页。汇报沿用指定的学校模板，共15页，其中10页主讲、5页隐藏备用，另附讲稿。报告、PPT和系统名称已统一，含旧名的界面截图已更新。

同日另完成网页界面优化，当前演示入口为童书编辑部风格。源码docs/ui_revision_20261102.md及同名目录保存说明、截图和检查记录；最终231项Python回归、16项前端回归通过。报告与PPT保留原有实验、流程内容，本轮不新增模型调用或人工评分。

随后补充网页动效。18项前端状态与12项动效生命周期检查通过；本轮浏览器画面验收因URL识别安全限制未完成，详见网页动效更新说明.md，不将逻辑检查解释成视觉验收。

2026年11月3日将电脑版导航改为顶部横排，内容区居中；手机保留底部导航。30项既有前端和动效逻辑检查通过，HTTP资产确认通过，本轮尚未截图复核排版，详见顶部导航更新说明.md。

真实样例《小芽的森林大苹果》包含4页逐页插画和云端配音，PDF、MP3、MP4可直接打开。单份样本共10次成功生成请求，230项Python离线回归与16项前端回归分别记录。图文细节偏差与单样本限制已说明，没有虚构人工评分或实际费用。

源码压缩包内含运行说明、验证记录、原始媒体和可复现绘图脚本，实际样例位于outputs/live-acceptance-20261024。完整书架数据库和私人.env未放入材料；新环境无Key时按本地演示启动，已有PDF和音视频不依赖Key。

使用本人API时按源码docs/api_setup.md在本机配置密钥与业务空间。不要把密钥加入公开仓库或课程压缩包。

报告中已填写的个人信息保留。其他材料里的个人信息空项、本人独立操作录屏、个人反思及历周过程记录仍需本人据实补充，不能由本压缩包自动替代。
'''
    target = WORKSPACE / '拾光故事匣_完整交付材料.zip'
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr('使用说明.md', readme)
        for path, member in files.items():
            archive.write(path, member)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        assert not any(Path(member).name.startswith('.env') for member in archive.namelist())
    print(json.dumps({'archive': str(target), 'files': len(files) + 1, 'bytes': target.stat().st_size}, ensure_ascii=False))


if __name__ == '__main__':
    main()

# 每周课程海报、营销文案与银豹

`weekly-course-posters` 帮助整理儿童课程排期，把同一份确认记录用于整图海报、分龄推荐文案和银豹选图。各环节可以单独使用。

## 安装或更新

下载本仓库，把包含 `SKILL.md` 的文件夹命名为 `weekly-course-posters`，放到 `~/.codex/skills/`。更新前备份本地改动，保持 `agents/`、`references/` 和 `scripts/` 与主文件在一起。仓库更新不会自动覆盖手动安装的副本。

## 使用示例

在课程项目中提供当周课表、教案、交接记录、品牌标识和已选风格参考。按需使用以下任意一条请求。

> 请用 $weekly-course-posters 核对下周排课，先出一张中文总览样张和一张单课长版样张。总览一次整图生成。

> 请用 $weekly-course-posters 把两个年龄段合成一条朋友圈短文案，共同玩法写一次，单场活动标清适龄。

> 请用 $weekly-course-posters 核对银豹封面和课卡介绍的对应关系，先列出差异，不保存。

默认交付中英文总览、双语长版和分龄方图。高清图及网站版均为 PNG。银豹课程首图按控件要求另行导出。课程介绍从「课卡资料」编辑，正式排课单独授权。

## 文件与验证

- [主流程](SKILL.md)和[调用设置](agents/openai.yaml)
- [海报制作](references/posters.md)和[返修检查](references/error-checks.md)
- [营销短文案](references/copy.md)和[银豹选图与发布](references/pospal.md)
- [核验格式和命令](references/delivery.md)及[本地只读核对程序](scripts/verify_delivery.py)

核对程序需 Python 3.9 或更高版本。有 Pillow 时还会逐张解码。真实排期、学员资料、门店配置、后台截图和凭据保留在使用者自己的项目中。程序不会登录银豹或发布图片。

需要定时准备下一周课程时，可在自己的 Codex 中另行设置每周五 14:00（Asia/Shanghai）的计划。安装本仓库不会创建定时任务。

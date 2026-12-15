# 每周交付核验

用[只读核对程序](../scripts/verify_delivery.py)检查采用下述格式的整周定稿。单张返修、未完稿和历史自定义目录，按[检查清单](error-checks.md)核对相应范围。不要为了让脚本通过而修改原始资料或补造确认记录。

## 使用

从本仓库根目录运行，项目路径换成含 `CURRENT_DELIVERY.json` 的实际课程项目。

```sh
python3 scripts/verify_delivery.py --project "/path/to/course-project"
```

已安装时可从课程项目根目录运行。

```sh
python3 ~/.codex/skills/weekly-course-posters/scripts/verify_delivery.py --project .
```

需要逐场候选或错误位置时仅在本地加 `--details`。输出可能含真实姓名、价格、地点与文件路径，勿贴到公开日志。程序只读，不依赖银豹。成功退出码为 0。读取失败、排期冲突或文件与清单不一致时返回非零。旧版字段不同请另行核对，格式不兼容不代表旧图损坏。

## 目录和文件

- 项目入口 `CURRENT_DELIVERY.json` 的 `delivery_dir` 指向本周唯一的交付目录，`verification` 指向图片核对 JSON，`schedule_csv` 或 `confirmed_schedule` 指向正式排期，`upload_dir` 指向同级 `05-` 网站目录。优先用相对路径。交付目录相对于项目根，其内文件相对于交付目录。
- 高清 PNG 分在 `01-` 总览、`02-` 长版、`03-` 方图。记录置于 `04-`。网站版在 `05-` 中按相同子目录、文件名和尺寸存放。临时 JPG、过程图及旧稿放在交付目录外。
- 文件名以编号和短横线开头。中英文总览用 `O01`、`O02`。长版和方图写明主题，无主题时用类型，分龄时附准确年龄，例如 `L01-雨滴乐园-双语长版.png`、`Q01-雨滴乐园-1至未满2岁.png`。所有图宽 1080 像素，长版及总览竖向，方图正方形。
- 正式排期采用 UTF-8 CSV，每场一行。两处状态均需为 `可取用`。示例仅说明列格式。

```csv
场次,日期,时间,地点,类型,主题,适龄,老师,课时或费用,双语长版,长版状态,预约方图,方图状态
A01,01/08 周三,09:00–09:45,小树活动中心一楼星星教室,感官派对,雨滴乐园,1～未满2岁,小叶老师,1课时,L01,可取用,Q01,可取用
```

当周有独立确认的课种对应表时，按[银豹选图](pospal.md)中的位置和字段填写。脚本按当前周读取，不跨周回退。缺表时仍检查排期和文件，但必须人工复核所有课种和卡名。

## JSON 字段

| 记录 | 所需字段 |
| --- | --- |
| 入口与图片核对记录共有 | `week` 为周一至周日的 `YYYY-MM-DD/YYYY-MM-DD`，`status` 为 `ready`，`sessions` 为场次数，`designs`、`ready_designs` 为图款数，`overview_designs`、`long_designs`、`square_designs` 为三类数量，`pending_designs` 为 0，`pending_ids` 为空数组 |
| 入口额外统计 | `planned_designs`、`png_files`、`upload_png_files`、`png_files_total_including_upload`、`upload_format`（PNG）、`upload_limit_bytes_exclusive`（1000000）、`upload_max_bytes` |
| 图片核对记录 | `designs_planned`、`highres_files`、`website_files`、`website_limit_exclusive_bytes`（1000000）、`max_website_bytes` 和逐图 `images` 数组 |
| 每个 images 元素 | `id`、`status`（ready）、`file`、`website_file` 以及分别以 `highres_`、`website_` 为前缀的 `pixels`（宽高数组）、`mode`、`bytes`、`sha256`，两个文件路径均相对交付目录 |

高清为 RGB，网站版可为 RGB 或 P，每张网站 PNG 必须严格小于 1,000,000 字节。脚本检查 PNG 数据块、尺寸、色彩模式、大小和散列。安装 Pillow 后会再执行完整解码，未安装时另用图像工具打开确认。检查通过仍需放大逐场看文字、插画、品牌、费用和年龄边界，线上状态须另行重开验证。

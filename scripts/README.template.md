<div align="center">

# 一至九年级教材 PDF

**China Textbook New** · 新版教材按年级、学科排好，点开就能下载

**{{TOTAL}}** 本 · 其中 **{{NEW}}** 本是 2022 课标修订版 · 目录更新于 {{DATE}}

[找书](#快速找书) · [去 kebiao.org 查课标](https://www.kebiao.org) · [想要别的版本](https://github.com/NBrangerF/China-Textbook-New/issues) · [English](#english)

</div>

我在维护课标工具 [kebiao.org](https://www.kebiao.org)，顺手把[国家中小学智慧教育平台](https://basic.smartedu.cn/tchMaterial)上的新版教材整理了出来，每本都标清是不是修订版：

- ✅ **2022 课标修订版**（{{NEW}} 本）：已与国家平台原件核对，文件校验值一致。
- ⏳ **现行版**（{{CURRENT}} 本）：平台还没出修订版，多是四到六年级和九年级的下册。新版一出就换。
- ⏳ **地理图册**（{{ATLAS}} 本）：平台不提供，用的是现有版本。

## 快速找书

> **下载慢？** 其中 {{KEBIAO_COUNT}} 本可以在 [kebiao.org](https://www.kebiao.org/textbooks) 在线翻原书，还能看每一课对应哪几条课标。

点册名打开这本书，再点右上角的下载按钮。超过 95 MB 的 {{SPLIT_COUNT}} 本，点了直接下载整本。

**按学科**　每本的页数、大小，以及课标对应、平台原页（有的话），都在学科页里<br>
{{SUBJECT_INDEX}}

**按年级**　{{GRADE_JUMP}}

{{GRADE_TABLES}}

## 不只是下载：用 kebiao.org 备课

[kebiao.org](https://www.kebiao.org) 用的就是这套教材。打开一本书，比如人教版数学七年级上册：

- **这一课在教哪几条课标**：逐课标出「主要在教」和「也涉及」的课标要点，附课文原话和页码，整本能导出成 Word。这一步是 AI 做的，人工核对还在进行，发现不对的地方欢迎告诉我。
- **从一课开始备课**：AI 照着课标，帮你起一份教案草稿。
- **在线翻原书**：点目录里的任何一课，直接翻到那一页，不用下载。

[![kebiao.org 上的一本书：左边是每一课，右边是它教的课标要点](docs/kebiao-book-page.png)](https://www.kebiao.org/textbooks/ed_006d5ed61c055eb63857)

<sub>上图是 kebiao.org 上的人教版数学七年级上册。金线连着这一课主要在教的课标要点，虚线是也涉及的。</sub>

{{KEBIAO_COUNT}} 本在 kebiao.org 上有自己的页面，在学科页里点「课标对应」就能过去；另外 {{NO_KEBIAO}} 本暂时还没有。

## 怎么下载

- **一本**：点册名打开，再点右上角的下载按钮。
- **大文件**：GitHub 不收超过 100 MB 的文件，所以超过 95 MB 的 {{SPLIT_COUNT}} 本在仓库里拆成了几段（`.pdf.part1`、`.pdf.part2`……）。书单里的链接下载的是放在 [Release](https://github.com/NBrangerF/China-Textbook-New/releases/tag/big-files) 里的整本，不用自己拼。
- **一整科**：用 git 只拿要用的学科，见下面。

<details>
<summary>用 git 下载、拼合分段、校验文件</summary>

只要某几科，不用把整个仓库拉下来：

```bash
git clone --filter=blob:none --sparse https://github.com/NBrangerF/China-Textbook-New.git
cd China-Textbook-New
git sparse-checkout set 小学/数学 初中/数学
```

全都要：`git clone https://github.com/NBrangerF/China-Textbook-New.git`，大约 {{SIZE_GB}} GB。

克隆下来的分段，运行 `python3 scripts/merge_parts.py` 就能拼好并校验。想手动拼也行：

- macOS / Linux：`cat 书名.pdf.part* > 书名.pdf`
- Windows：`copy /b 书名.pdf.part1+书名.pdf.part2 书名.pdf`（有几段就按顺序列几段）

用 `SHA256SUMS.txt` 核对文件是否完整、没被改过（拆分的书要先拼好）：

```bash
shasum -a 256 -c SHA256SUMS.txt                   # macOS
sha256sum -c --ignore-missing SHA256SUMS.txt      # Linux，只核对已经下载的
```

</details>

## 和 ChinaTextbook 有什么不同

[TapXWorld/ChinaTextbook](https://github.com/TapXWorld/ChinaTextbook) 帮过很多人，kebiao 早先的教材也有不少来自那里。只是它的义务教育部分很久没更新了：小学语文、数学停在 2024 年 6 月，初中语文、数学停在 2023 年 3 月。这里只管一至九年级，换成了最新版：

- **新**：{{NEW}} 本已是 2022 课标修订版，平台一出新版就换。
- **标得清**：每本都写明是修订版还是现行版、从哪来。{{PLATFORM}} 本与国家平台文件校验一致，附平台原页；{{LEGACY}} 本平台暂时没有新版或不提供，沿用 ChinaTextbook 的现行版。
- **连着课标**：{{KEBIAO_COUNT}} 本链到 kebiao.org，能看每一课对应的课标。

## 详细目录

{{OLD_ANCHORS}}

每本书的页数、大小，以及课标对应、平台原页（有的话），都在学科页里：从[快速找书](#快速找书)的「按学科」点进去，或者在找书表格里点学科名。

## 更新

国家平台出了新修订的教材，我会把对应的书换掉，旧版留在 Git 历史里。

<details>
<summary>给开发者</summary>

- `catalog.json`：给程序读的完整目录。学段、学科、年级、册次、版本、是不是修订版、页数、字节数、SHA-256、平台 MD5、平台原页和 kebiao.org 链接都在里面；拆分的书还列了每一段和整本的下载地址。
- `SHA256SUMS.txt`：每本书的 SHA-256 和路径。
- `python3 scripts/check_updates.py`：对照平台公开的教材清单，查带 ⏳ 的书平台上是不是已经有同一出版社的修订版，以及平台在这次整理之后有没有又更新过哪本书。
- 这份 README 和各文件夹里的 README 都由 `scripts/build_from_kebiao.py` 按 `scripts/` 里的模板生成，改文字请改模板。

</details>

## 一起完善

- 发现错版、缺页、链接打不开，或者想要北师大、沪教、青岛这些版本，[提个 Issue](https://github.com/NBrangerF/China-Textbook-New/issues) 告诉我。
- 觉得有用，点个 ⭐ Star，或者把这份书单发给同事。

## 来源与版权

- 教材的著作权属于各出版社和编写者。我做的只是把国家中小学智慧教育平台免费提供的文件（平台暂时没有的少数几本，沿用 ChinaTextbook 的版本）整理到一起，方便老师、学生和家长学习、备课。请不要拿去商用。
- 如果你是权利人，觉得哪本书不该放在这里，[开个 Issue](https://github.com/NBrangerF/China-Textbook-New/issues) 告诉我，我会尽快处理。

## English

Textbook PDFs for China's compulsory education (grades 1–9), sorted by grade and subject. Since autumn 2024 these books have been switching to new editions revised for the 2022 curriculum standards; this repo collects the new ones.

- {{TOTAL}} PDFs, {{NEW}} of them already revised (✅). The rest (⏳) are current printings: {{CURRENT}} not yet revised on the platform (they will be swapped when it is), and {{ATLAS}} atlases the platform does not offer.
- {{PLATFORM}} match the file checksums published by the [National Smart Education Platform](https://basic.smartedu.cn/tchMaterial); the other {{LEGACY}} are marked with their source.
- {{KEBIAO_COUNT}} of them have a page on [kebiao.org](https://www.kebiao.org), which maps each lesson to the curriculum points it teaches and lets you read the book online.

Browse by folder: [小学 (grades 1–6)](小学) · [初中 (grades 7–9, plus grade 6 in the four-year program)](初中)

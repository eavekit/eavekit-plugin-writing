<img src="docs/banner.svg" width="100%" alt="写作：一停手，草稿就存好了">

# 写作

屋檐 EaveKit 的一个插件。做什么、怎么装、有哪些设置，都在 [eavekit_writing/README.md](eavekit_writing/README.md)。

## 开发

```bash
pip install vendor/*.whl   # 先装这里的，免得装到外面同名的包
pip install -e '.[dev]'
pytest && (cd web && node --test)
```

换成 PostgreSQL 测，会清空那个库的 `public`，只能指向空库：

```bash
EAVEKIT_TEST_DB=postgresql+psycopg://用户:密码@127.0.0.1/空库 pytest
```

框架的安装包在 `vendor/`，换新版就换掉这个文件，再改 `pyproject.toml` 里的版本。

## 发版

1. 改四处版本：`pyproject.toml`、插件类里的 `version`、`web/package.json`、说明里的升级记录。测试会核对。
2. 合并以后打标签：`git tag v0.1.0 && git push origin v0.1.0`。
3. 自动检查会打包并发到这个仓库的 Releases，里面有后端、前端两个安装包和哈希。
4. 站点把安装包放进自己的 `vendor/`，写死版本和哈希。

自动检查用的是框架仓库里公用的那一份，不要在这里另写。

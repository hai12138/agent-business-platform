# 部署步骤

一台服务器、一个安装包、一条命令。更多细节见 [部署参考](REFERENCE.md)。

## 0. 准备

- **服务器**：Linux，x86_64；建议 8 核、32 GB 内存、200 GB 磁盘。
- **Docker**：Docker Engine 和 compose 插件，`docker compose version` 显示 2.24 或更高。
- **域名**：一个解析到服务器的域名，例如 `ai.example.com`；防火墙开放 443。
- **证书**，二选一：
  - 有证书文件：准备好 `cert.pem`、`key.pem`；
  - 没有证书文件：服务器能访问公网，并同时开放 80 端口，安装时自动申请。
- **安装包**：把 `abp-full-1.0.2-amd64.tar` 和 `SHA256SUMS` 上传到服务器的同一个目录。

## 1. 安装

```sh
sha256sum -c SHA256SUMS --ignore-missing        # 应显示 OK
tar -xf abp-full-1.0.2-amd64.tar abp

# 有证书文件
sudo sh ./abp install abp-full-1.0.2-amd64.tar --domain ai.example.com --tls file --cert cert.pem --key key.pem
# 或：自动申请证书
sudo sh ./abp install abp-full-1.0.2-amd64.tar --domain ai.example.com --tls acme --email you@example.com
```

几分钟后屏幕会打印访问地址。安装目录默认是 `/opt/abp`；要装到别的目录，在命令前加目录，例如 `sudo ABP_HOME=/data/abp sh ./abp install …`。安装会记住这个目录并创建 `abp` 命令，之后所有命令都是 `sudo abp …`，不用再写目录。如果提示 `sudo: abp: command not found`（部分 CentOS / RHEL 系统），改用 `sudo /usr/local/bin/abp …`。

数据库和知识库数据在 Docker 数据目录，默认 `/var/lib/docker`；要放到别的磁盘，安装平台前在 `/etc/docker/daemon.json` 设置 `data-root`。

## 2. 改管理员密码并登录

```sh
sudo abp admin-password      # 输入两次新密码
```

用浏览器打开 `https://ai.example.com`，用 `admin` 和新密码登录。

## 3. 配置模型

在平台里打开 **系统设置 → 模型配置**：
- 添加对话模型并填写 API 密钥，智能体才能回答；
- 再添加一个 **文本向量** 模型并填写 API 密钥，第 4 步要用它。

## 4. 启用知识库

```sh
sudo abp knowledge enable --admin admin --embedding-model "<第 3 步的文本向量模型名称>"
```

启用后验证一次：新建知识库 → 上传一个小文档 → 等它处理完成 → 用检索测试搜一句文档里的话。

## 日常维护

| 要做的事 | 命令 |
|---|---|
| 查看状态 | `sudo abp status` |
| 升级到新版本 | `sudo abp upgrade <新安装包.tar>` |
| 回到上一个版本 | `sudo abp rollback` |
| 备份 | `sudo abp backup --offline` |
| 恢复备份 | `sudo abp restore <安装目录>/backups/<时间>` |
| 更换证书 | `sudo abp cert 新cert.pem 新key.pem` |
| 查看日志 | `sudo abp logs platform --tail 100` |

- **升级**：升级前会先停服务并自动备份，升级失败会自动回到旧版本。升级期间平台暂停几分钟。
- **回滚、恢复**：会丢失之后写入的数据，命令会要求再次确认。
- **备份范围**：备份不包含知识库里上传的原文件，原文件的备份方法见 [部署参考](REFERENCE.md) 第 8 节。备份目录要另存到安全的地方。

## 出问题时

1. 先运行 `sudo abp status`，看哪个服务不正常。
2. 再运行 `sudo abp logs <服务名> --tail 200`。
3. 把这两条命令的输出发给我。

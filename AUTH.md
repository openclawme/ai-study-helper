# 邮箱 / 短信注册配置

## 邮箱验证（全球可用）

注册时可以直接填邮箱。服务端用 `SMTP_*` 配置发送验证码：

```bash
SMTP_HOST=smtp.qq.com
SMTP_PORT=465
SMTP_USER=你的邮箱
SMTP_PASS=邮箱授权码
SMTP_FROM=你的邮箱
```

登录页会通过 `/api/mail_policy` 判断邮件服务是否可用；可用时「注册」不依赖手机号。
邮箱验证码 10 分钟有效，和手机验证码一样限流、限尝试次数。

## 中国手机号

继续使用阿里云 PNVS：

```bash
ALIYUN_PNVS_ACCESS_KEY_ID=...
ALIYUN_PNVS_ACCESS_KEY_SECRET=...
ALIYUN_PNVS_SIGN_NAME=...
ALIYUN_PNVS_TEMPLATE_CODE=...
ALIYUN_PNVS_SCHEME_NAME=...
```

## 海外手机号：腾讯云 SMS

非 `+86` 号码走腾讯云短信（TC3-HMAC-SHA256，无需安装 SDK）：

```bash
TENCENT_SMS_SECRET_ID=...
TENCENT_SMS_SECRET_KEY=...
TENCENT_SMS_SDK_APP_ID=...
TENCENT_SMS_TEMPLATE_ID=...
# 海外短信不要求签名；如需填写可加 TENCENT_SMS_SIGN_NAME=...
TENCENT_SMS_REGION=ap-guangzhou   # 可选
```

要求：
- 腾讯云短信模板中放一个验证码变量，例如 `您的验证码是 {1}`（海外不需要签名）；
- 号码要带国家码，例如 `+65 9123 4567`；中国大陆 11 位号码按 `+86` 处理；
- `TENCENT_SMS_READY` 为 false 时，海外号码会提示改用邮箱。
- 当前海外短信不要求 `TENCENT_SMS_SIGN_NAME`；如果腾讯云控制台要求签名，再配置该项即可。

## 测试

- 邮箱注册：`/api/register` 传 `{username,password,email}`，再 `/api/register/verify`。
- 中国手机：`/api/register` 传 `{username,password,phone}`，走 PNVS。
- 海外手机：同一接口传带国家码的 `phone`，走腾讯云 SMS。
- 未配置任何短信服务时，登录页仍可用邮箱注册。

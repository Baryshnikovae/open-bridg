# Подключение Windows к MacBook через SSH

Оба компьютера должны находиться в одной локальной сети. Вход в GitHub или ChatGPT на Windows не нужен.

## 1. На MacBook

В терминале:

```bash
ipconfig getifaddr en0
```

Запомни IP-адрес MacBook.

## 2. На Windows

Открой PowerShell от имени администратора. Выполни одним блоком:

```powershell
Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
Set-Service sshd -StartupType Manual
Start-Service sshd
$mac = Read-Host "Mac IP"
if (Get-NetFirewallRule -Name "OpenSSH-Server-In-TCP" -ErrorAction SilentlyContinue) {
    Set-NetFirewallRule -Name "OpenSSH-Server-In-TCP" -RemoteAddress $mac
} else {
    New-NetFirewallRule -Name "OpenSSH-Server-In-TCP" -DisplayName "OpenSSH Server (Mac only)" -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 -RemoteAddress $mac
}
whoami
ipconfig
```

При запросе Mac IP введи IP-адрес MacBook. Запиши имя пользователя и IPv4-адрес Windows.

## 3. На MacBook

```bash
ssh -t USER@WINDOWS_IP powershell
```

Замени USER и WINDOWS_IP на имя пользователя и IP компьютера Windows. При первом подключении проверь отпечаток ключа сервера; затем введи пароль учётной записи Windows (не PIN).

После подключения можно выполнять команды PowerShell прямо с MacBook.

Для передачи файлов используй scp, например:

```bash
scp ./method.pdf USER@WINDOWS_IP:method.pdf
```

## 4. Остановка сервера после работы

На Windows в PowerShell от имени администратора:

```powershell
Stop-Service sshd
```

Для повторного запуска:

```powershell
Start-Service sshd
```

Не пробрасывай порт 22 в интернет. Если IP MacBook изменится, обнови RemoteAddress правила брандмауэра. Для SimInTech может потребоваться дополнительный мост в графической сессии Windows; сначала проверяем SSH.

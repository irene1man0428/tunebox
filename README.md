# YouTube Enhancer (tunebox)

YouTube와 YouTube Music을 한 앱에서 쓰는 개인용 앱입니다. 설치 파일은
[최신 릴리스](https://github.com/irene1man0428/tunebox/releases/latest)에 있습니다.

| 기기 | 받을 파일 | 설치 방법 |
| --- | --- | --- |
| Windows | `YouTube-Enhancer-Setup-<버전>.exe` | 실행하면 설치됩니다. |
| Android | `YouTube-Enhancer-<버전>.apk` | 휴대폰에서 열고 설치를 허용합니다. |
| Mac (Apple 칩, M 시리즈) | `YouTube-Enhancer-<버전>-mac-apple-silicon.dmg` | 열어서 앱을 응용 프로그램 폴더로 끌어 놓습니다. |
| Mac (Intel) | `YouTube-Enhancer-<버전>-mac-intel.dmg` | 위와 같습니다. |

Mac 앱은 Apple 개발자 서명이 없어서 처음 한 번은 막힙니다. 시스템 설정 → 개인정보 보호 및 보안에서
**그래도 열기**를 누르면 그다음부터는 바로 열립니다. 터미널에 아래 한 줄을 붙여 넣으면 이 단계 없이 설치됩니다.

```
curl -fsSL https://raw.githubusercontent.com/irene1man0428/tunebox/main/mac/install-mac.sh | bash
```

설치한 뒤에는 앱 안의 설정 → 앱 업데이트로 새 버전을 받습니다 (Windows, Android, Mac 모두).

Mac 파일은 모든 릴리스에 붙지는 않습니다. 최신 릴리스에 없으면 Mac 파일이 있는 릴리스(1.6.3)에서 받으세요. 설치한 뒤 앱 안 업데이트로 최신 버전이 됩니다. 위의 터미널 명령은 알아서 그 릴리스를 찾습니다. 만드는 방법은 [mac/README.md](mac/README.md).

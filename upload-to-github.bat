@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It closes programs holding source files, copies the configured folder into
rem a GitHub repository, creates one commit, pushes it to the configured branch,
rem and pauses before closing.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be uploaded.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Use owner/repository or a full HTTPS GitHub URL.
set "REPO_INPUT=owner/repository"
rem Every upload goes to this branch; it is created remotely when absent.
set "BRANCH=bob"
set "COMMIT_MESSAGE=Upload files from configured folder"

rem Paste the token here. Required permissions: Contents read and write.
set "GITHUB_TOKEN=PASTE_YOUR_GITHUB_TOKEN_HERE"
rem =========================================================

rem The GUI is embedded as compressed Base64 as a first-run bootstrap.
rem After the first successful push, the BAT loads upload-gui.ps1 from the
rem cloned GitHub repository and keeps that copy as the source of truth.
set "POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "OLLIE_GUI_FILE=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.ps1"
set "OLLIE_GUI_GZ=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.gz"
set "OLLIE_GUI_FROM_REMOTE=0"
set "OLLIE_GUI_STARTED=0"
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA808aW8cR3bf51dUlAFmOprpnZOXIqxJipIIkxLBoSwpXEJuzhTJXvV0z/ZBUZEJaL0r2/IhKeuFjfgI4s1u1nAi2bsBbNmSLSA/JeFQ0qf9C3mvqrq7qrtnOKShRQSbHNbx6t313quq+cujJ39LzlyYvzJzYX7h1MlGrme4RreYI/Bv1btm+u2ttfys5Xh0wWlfpa5XEl2+a9qbomvZcfxE+9xO2wo69LRp0ZyWy7WoX25BV9tfdDqUlF8BSKZjkwXDp56fy8+5ruNOt31oW3LpBnWp3abkJCm0fKdXyOWmO53yyvUezJz2PNpdt66fM7qUtK57Pu3qF02741zz9NOO2/UOGHvKNa4Bhrmc7xo9coNhne9SzzM2ccH8FR1Qpz3ERF9xWoycosaG+e51MYGRuu2YnbXVLBT0RQ5vxtlZm5pqbTnXitE0eb2S0loAMRDPN1w/6BGKDCmoAw5aaybwfcf2YMnzLx9u5nzbsWEak0I0kRO9y362DVAEifiLrunTMhsfUSMNpzumT6q53Vwue+XpXs8yAabJl7WNdYu+YnqBYbX86xb1gOGjTAStmnW6PfgT5q/QHX+Z2h2KEjtFN4zA8ov5DcPyKChgvu1tGW6v5QQuU6yXCrnAg4FCLU4of4VKkt0a/q6dSvQrqJ7I5XrBOiBLPGpYtEPaluF55LxlmWAvgd3h0iJThH/Iceb2XHMbbIKsO45Ftpxt6gIg1sGBJecL1YwlAzxhPCzOOrbvOoKh+gWPukuGafvkNUUz2D916LRlsZFA2bx9sTvirPNgMl3zH2nnlAOY0plgA6y4BDYTUO1ENPm0ZXD0QATRZx0/qWNAzhQcETgBfcZxQaYtAA1zKvGwFWMdnQM04hpx+2zgeqCVJ8UHTz9r2J24e5l6COr4SdKhFt1EXt8gF3od+MDYukw3TWTrCbIbT1p0Ao/O2T51ExOZhEIUyLy9bVgmgsqav0CNbTpgPlPTAQB2"
set "OLLIE_GUI_B64_02=c4pmoNvJQjihB+YGKV40O/4W+XtSI6+9Rs5Sc3PLx7+0aNANRaou9QPXjrEWC3Ou4SKAA902gRbAmLfEg7klFM+AV90y296SASv38MdJYtNrRG4vaoMwwAk6+O850PKeR4uVEoH/OBllUi2FRMBnSakkBPligiUITcskB5kT0fI3MCmwrIE4iXH6KdPrwWZXVEAqAnJ82vbB1FGortkRsjpvMxMqsp9z29T2p91Nj9CkxKgeMklvdWFH3QKGst3yJFH+1qfBNqct0/BOZM2dtcByYDHYQn1yktNGfkpmjPbVWccCy5givFOPmrQTuR8rRzGt5YD6zriBt0U2TFiXT4pbi0zhFf7+lDAc9NOu0wXGrBdrzWaJ1OrjJVKdaGrK2KnU2AaMrU6CkozXtDQ6S9QmTuBbpk0FKtBSzFyvMQk/qg2tROp6ZWNkDa3D+FhDxyUNHU9oqCQiiIosxkDkUYkk9DQxGHcbNlgQkhq/mxIej1pwGzJ8ssF/CUlIPcPF58N2yj+lZJjkXw04B5Q3mtpAtnEkYGsxN+0uU0yBStSiz1L0ryeypi0A2YedugymaNibFj0Neym4SS/yDWF7sQqI4/+h9GoNSXy1xnCRiMgQo44SOQ1bYSlmWUksWRIEZHiM3VzhJTmsxZ8QtJi2ibENUcOV8nIYEndESGtSj7xULGTGSB3LKpRIIRG0YCvGQS5lIeaiYUPI5o4YDyGViablALxQl+rzyHqn16Luttmm3mijdAjbkGI5SvIhjGsrUZKCqYiPVoHvQdtfMK6DORT5r5eBfL1FfxGAGpiGpa3JAZPHxpPl7gXbhBFLrgPrewnXK8ZioCMGzEshg+gdkST99PzC3Mr84lwIqoVUrMAUdTvnQKkddAE5Ka5FIAn0LthXbeca7m6VOK5fhO2ECx7aq3H7eX+LulFHrSRFhgxTaKzHjXM7PTBmFoM04lYI7TyHBWlNqRFifsARnXq1UqnIxIwglRKZBY2G6BQj"
set "OLLIE_GUI_B64_03=M/5JB5G0YUMbILBQEvaGky2uhExDfseCW100XLAja9orXrC7TI86yF595vorhrUCSJcIBpZILuJVa44JXFR8UKElCWE6efRFxhoD1xASgoTR9dVFIooTikISf6dmBKjTMAiU0A+87O4V6nZNG3IvYB7AkVV/MHGQn6TpYFmLsFvM6RSNXz1lWfPdHtBWPOYCxX5300W3dOwQqsF8BDgj6trMWpe7zLoE5nGWDfrHafN4D+YAlpRvS12Qbmx6kpUwUcwEpgVZRzjmZXo9jJFeDBUYsYJ3cYF3zCN7MSnDyGB9EESAcoFXitu5Pq2usT7UJC8xx4jVJjE1YVQAQxqbBONxhR20uuj2XizvzlB/AZg3GscixejF3uUcpR3aice4dCM1JkHi6rxdIucDf031U8gtyHsxCZjO5Fq0vEvBVvxlanjQ/2L509oKfNgM7EOolMEqcQnLgA1vyXfZEoE3a1jWOuQPLxb1ObsTmnYaZ1iaR1GYzSk1Sk3sFYPDq6woCMtVG4HNSMdM3LlKyxxgyEEBViqRMtKX8G8KaBcBHuTljnsdK4ms9BG7yKg0GldLsyqmHVYy5fW3XJirlm3HJxBren6ZJWTlBROWM1gSQRhAwjoYsViXgdiAupom7Zn+lgsBwTER8HVMF7QUEe04EEoieLoDRjTFoR2T/XbehZbTAU9ZgLDV+fM6flybmgLTCzuKbKKmr7gmiq1Y+NnPCjwbyNOQshhGHrNSlbyQEVNT89456D3vXtwCKls9o02LCncUurKgD8JQAaKQiH4SM4SXYrHCzPLsFmwD8xD1JTiucKQMYTcP0tuB68EHBE/KUkmbsEKVWkK7CFEaLZ9f/znIIZEscaZTC+xhW9SkcTH043orWOd8KipI6AvU3oSskLGfbYmSABS4oLw+UhovUPbAU/kEx6eHX9FZ8bwMCXQhgFDR6JQ3A1PvedUCKYO2p2YUxQoo0zbXRI8U9E3TL2iDZrASRZn+IkOYZSww"
set "OLLIE_GUI_B64_04=x/QzRFKjVDJ3E5xuUQt4HLK6DBEvYAFOu0dd/zoJISdNjquEzvw+w60iax0vlSnRDTqoem0tr/goDNm5hsWRBCooJlS6EmqArkJ6WoToUBgd9QILneZqRjIEgxORzypsWom1We1MWleLaRPAkZmVDCehwiYbhokF7GsmyAP9doic4iXUwxHIe2EZZ2PDY46/coKEf5RhXZm3cc9xFhsnbCEP+SDjwiK350XTjuAeJ2P1ElEFRaqqMqyGwchafp2dYaCN8ymrAo6us0XW1IkjCGBI0BZBGbDLRuiFWsOQ0xNRRgSF9abbKxlD0ZZGH6nSPFQ3UjqSIv8ARVFLIInKVcQImwVjkd0ofW0m48wuJZ5ShowgyFQEeZDouLXZibgx7mmn5ZghGD5WjQTVGnUkDPA/tXraOEKGCFTUTil6hSHn6LXIBWKYwLxpIYMjxxMRLfj5aXczwEIbMokUV4HlgsRDm0wmp0cylIEcH8r1JCMGTU0IYcCRwVDbiOxC0DiCNSTBc3GWN/009LyNWRz3XrJgXyMQfcwZ7a3BoQSCHh5cXdET1Q0ty/Dx37Gl+VMkjzOEjuhRvUw7lpqxm2qhFgRIA0DnsxAhxSErHrjkrqqg/NT6rINafAwTBiy6ADc3IX73RA2c+zKWOHtT5BhsMkXB+/LPHdMmWFrVDq33UQ6WsUWv8sQKxv0DdZ0f45GjPOWwjpgXPgDncsuitEfKiyYQ4lEI4DoeGa9UUvVrtslj0cjKuBMxiAtSOqfyQYuq4oOTueyMrMySn/gaCsZ3cZBPlHso0c2ECi6U99qu2fOn2niawSyLr4OnYpsu1u9RoIkqOjv6AFqiww92hjBWIvUKp+EsNbBuhP9GmM2OTiZLpCnOZJcMm1rkULMnSqQxIc0+ZbhXR5pdBdWrNgDCGJ/Nz9lHXRvPzMbGS2Ryks/GgJaMjnmdHbkBBrWmOOJbDPDkdFQAVVy/OjaBh3+C+ul2G0+HRgQwWYW18cCn"
set "OLLIE_GUI_B64_05=OiF4f8axOoegQD545Nw37auHmM8IqKP2jEPIL5cecKe+YC4Y66AK2QWHsGTADp/iZrYvX0o2XE42sOOuZCM/95JaMwnIs1/SqA3ICGG2uJ1RrQwGgEdk7LYHjBYXQAYPAWdBNwPLcIchZPt4lB4eAq7l5RPCA0djJtEBz7NAN3w59YNUAPmuxEuZp2xMPtIUdkaGoRj+ltvBYbHtLAOrJcdkqGDiB4Ij+cuaPFNwNTkLm8NJXJZEiE+ZDWhSfuAPSLEPcm98HWCwsq64hu312F0BFXAmi7FZoFVYNNuu4zkbPrlsAGrkwjxsm0xL8BeKWEuyjokGUY1kJI+44NEBN73CSps8ejrwHX5Ab7JSB7tdk4vzdjEuw+q4A862ur+CeUVSSY9UtU9ciuL2JP0hyWXwhKmpc46tFDzyPUb3wVrP+CNNOZJ285lH1W4+W9bfmG3KCIUrMpMUTWCDFU3AqvGs4XaWIajK1oRM1ojrcGt5frsmo8I7a7BrpRk9rxhWQIdpVra6sGkRF5R4Ro/cUCjiNl99QfJv4S5TZr4rxI+UL8GuSMqXQWKkzC9HVCtNUhZ3I2rj5NUIszJfPrE438zLTMSTepMjsI3YDlmeUcMWr42pqxcFT/XoJlijqQ3HR2JNjEYujlFDiEJqHt7pKSo80g4cHROkKSoVt7M4E++AjGBa+JMPDreSwtMf7vRv/er5x5+T//6G7H/w5t6jr/cevr33+F/37/yx/9bX/btfFcQMFrwvQUKTsMX0EspIMDR+d6bVdim1BTAcNopPSYzD8MbcoZ2WiddrBKxFY4ddC51xdmJPLLpMW+5iTpz3oP9utQ2LiutvA+4Cy6NCp8YBzEL+AbHEgR5mcgICuIkaxO58nuJVVJWO04KYS0NtLxx1tM2yWsHLOls8mzip7E5gIRW0j0poHkBFZAyTYDoxFQm8eHKSEzrNOaVoNF8PV/ZNn0k+baeFbEVEtGrMa1QbIWJjlRixRk1YabbH"
set "OLLIE_GUI_B64_06=YKC5pdbq8IEpXnFYhDgD8TrIzQvWh+C6990/Pf2PL/v33t2//wc0ov6D2/1bnwPiz354nxnVl3f3Ht7ce/hF//6Hz95+/fmvvt//5Hb/zqP+73/NKKpXkaLmWEjRuERRrTmUItkHVish0zmHE2xnBGhDh4RkomzWIS7rZNN7fmFhfo78BFKzsXFGwPg40xWUjPDk47EnrzeGUsAyIkFAbXSZhDDjeLw4cji+zDf6YZxg1LMb/Y5tU7Zl426dNpJag2ljLbKTRrMWCw92OIHnQHMRkGRXWBwlupK8oDbE2FT8NZmglcEa/ezJv+zf+cPek8/2f/llId6qUUCCSklF65WhAhYpsxDxYcxOUKWSMJC+lVBzeXFNbG8H1yWpvT3VOn9heXbuyqn5ZSxKgvf55Ivnt957+v2DAtkV5USSGEh2eRUpXk0cj7LSaqMeVpRUdAr/c/PfC+S43CqftmYAA5/GMnfOjKIcN5bF/eukkpbDGKuw9+j9/nfvP3376/2bvwQ58uCn0P/mz5w65qw++ar/6c3nH9179uHdAvNDdTFwiDS1o6HTf+uN/d9+eTh0JsaHoXNGUpRDIrP/3T2+yfR//22EjCwtpvDVI0Ln3r//3t1nDx7EpJ4xfXJ2ZWWphaQiKz2PrDhXqc1IrTabo7A+l3f57dBsj9Ss/D93SRL2WkTLUGd079ln7z7/9Hf7nz75sc6I1c+O7ook1LOJip0QX5bfY+LSP0kyVUgWZqw/nOiUqfxwa/+T71B5nt6/DX/0P3lj/93bz3/zYATLRVMZqsvZiIgQ7PPP+o/vSojcuwPxmAh5jpP92+/03/782YPP9j/8WlitFvEAgbp4NZQehQ8MZooPX30ELrr/+Gb/j+8UhKEegbbnH3/9/Dd/Ao5CeBkDh3Dt+Ue/fXr7zf5bj/bv3H5273ueIuHPt94YxVJRy1AJOpS383QpQ7Wfvv5t/81Hew/v93//IJIlJ4sT/r83X+eNew/f2f/g"
set "OLLIE_GUI_B64_07=26cf/ZrjDOna3uOPnj5+f//W7wBB6P3L43f7t/7r+Yf3n37xYf/uv+09fA8G9L//U//99+RYGgAWQguBwI3FbfVm5ComGpIpTYwUdP6YSIznhcOchcRCyaxc6W2jkvQmXy5mzeCXjWAv9sI78y7vKGSOFjv3MS6WV20umGOZY0csVNUnmiVSn6xpmUAOzihreKxSw+wta/6Rs8GJEhklF0qvOCSjZV4nG8s4sx3tEIq//hmiK+lVJJWhltHzaOesyZiTlXG+exvMKLZC8HCSIfLUs8nsZawapWoNKSs+INFRrKb6ouwlTW2aB6EbzmBCpTLF/lPIrUxkkduYGD3shyz2r5LZhfzJIlh/xfSwsB9XiEblIpuuyYe5pr0k1bLldLDOWYb5L2dZsxazrBpn88ODL3a++sICsCQZEml4rdJs82uq4YqApsVjXDBnalPXbOt492TVYT53TTgVTeEP4xm/SlLIV/RKFa804Ida+KEpPlQr4kOtWZDcC+TfTlfCYpk1pNbyesY1G3Qt6AYWXopmt7Kk6Mv12T2vsCYYdTi9a+KmXqRcprFpO57PnsaG/dF6aeEjL6/wR7dyAT/vsUOjEuSL4SvcsDi+KZ72IT5RZ/TgTx2Tep27Ouj7AdSRgHD0cjcBkb/ZFfhJ73LV0v1Rd4/JUTYPeaHw3Wdqn4vegIYnNFkpn0qa9FayEAVIBONkwqM2OVLCU0KJ2JKKEZ7467C9TuoVLcWY+Hl2mhSpTxwTmjbFt8EZsQC1s2nj5gwoRIsrJOIT1WIIV1wJqbHrt0ykcUE6PsNgQzQFoRSiqNIjiJ2/1zM8VjgeVdrgfqjR3hI3ttG1ENMmKXejXLZHfEbXjhCGLrQ5ApOlHfFofhoWE1+S1gXiPOZF1+Lxl7IaL2sZWCeUZFdlstS7qyWOhmeZbxFsEuWja0yS0t1kY6c4we5cJ/1RUvxC6l1j51JiPl4rEYDLZFzcjcnvSNEbd7/6OQgKWPDFoGjS"
set "OLLIE_GUI_B64_08=EZsS6YXufjVregJXPpJfQhYPV/JtEQfyglomiIYW3Y/PzOnjMl1GeVlcgRRHZ6s9rx3ADtAV+9dLseoxRnXYd4us5Xei5stSc70Zv+LrUba5hF3Fit6osbt8aRr4F5YUNfJ3BHa6Cely39KW4VEZyvDZYzg7mnzKNTd8FQWIN0ZBoSmhEAaEXLTSA10R0rejY+9d+VKbYZtd/igUc6gRTh/ZuAHT+VPnbfbyt14fNAj33BWzfVVsudG7nsSOP/wVRV7EdZIORwGBPsf7+MAtJ2C39thZeWhBpy3HgX1UANFXHN+wzuJAYR9ZsWdY/r2BwfXu1I0q/1XDXxBrb4ilShFueHAJCYPc0uI3JXPKKqn453hM1AAGxy80BsEob1Iet+IRUMpXh68gLJ+AKqYuZqbHY9BZTPo3Sf2GxnKS3Ph7D9AoKruqFF6keoKIUUhIJfyrXFZ2mWg/ygC1ymespUfrsi+QW49ntDIHkQHjUiaMSwhD6FgLX6BEPdxFHJc2UVjwJ6QOUbSG5hw3M3+QuPAtzcGjieLQnUNkKschV0ndz05zfJl2nW067QupaNnfWZNeUP4KIrYNZlUI0NYBs0MZe0bkH93bUvtDexc3iIuHUMcMK8dEO51gDhicSkczUcyqQT1/8739D7561eaViWNZZIfl5sjl8Ery3sP7GA7zYsbewztRlNz/5s/9e1/23/68kIKWKNzGEBmQZ08+5nAL8neyqVfvD8NuyY5ZonJEgWSxAE+Y3gxPmPYe3Xn25J/3Ht7c/8/PeP2Vc1XUeUbmAgcKE0UZOkvjEx64JZE+ilHweypgBrh9stvnneKN4Qs4vQT8mPWiU2yB3XXa6dDOmcAMX8vi+SY72r+CX9WIXzBymLezCYD8Gebg58TJ4bIRc69SzngSm8Q6fBWrPIM1LXBm1nWsecAeGn5jIDJ02Lcpql/6txyA/0X2a7n/A2lxgZ+9UgAA"

set "WORK_DIR="
set "ASKPASS_FILE="

if not defined GITHUB_TOKEN (
    >&2 echo ERROR: GITHUB_TOKEN is empty in the configuration block.
    set "RESULT=2"
    goto :cleanup
)

if /I "%GITHUB_TOKEN%"=="PASTE_YOUR_GITHUB_TOKEN_HERE" (
    >&2 echo ERROR: replace PASTE_YOUR_GITHUB_TOKEN_HERE with the real token.
    set "RESULT=2"
    goto :cleanup
)

if not exist "%SOURCE_DIR%\." (
    >&2 echo ERROR: source directory does not exist: "%SOURCE_DIR%"
    set "RESULT=2"
    goto :cleanup
)

where git >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: Git was not found in PATH.
    set "RESULT=2"
    goto :cleanup
)

where robocopy >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: Robocopy was not found in PATH.
    set "RESULT=2"
    goto :cleanup
)

if not exist "%POWERSHELL_EXE%" (
    >&2 echo ERROR: Windows PowerShell was not found.
    set "RESULT=2"
    goto :cleanup
)

rem Accept either owner/repository or an HTTPS GitHub URL.
set "REMOTE_URL=%REPO_INPUT%"
if /I not "%REMOTE_URL:~0,19%"=="https://github.com/" set "REMOTE_URL=https://github.com/%REPO_INPUT%"
if /I not "%REMOTE_URL:~-4%"==".git" set "REMOTE_URL=%REMOTE_URL%.git"

if /I not "%REMOTE_URL:~0,19%"=="https://github.com/" (
    >&2 echo ERROR: repository must be a GitHub HTTPS URL or owner/repository.
    set "RESULT=2"
    goto :cleanup
)

git check-ref-format --branch "%BRANCH%" >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: invalid branch name: "%BRANCH%"
    set "RESULT=2"
    goto :cleanup
)

set "WORK_DIR=%TEMP%\github-upload-%RANDOM%-%RANDOM%"
set "ASKPASS_FILE=%TEMP%\github-upload-askpass-%RANDOM%-%RANDOM%.cmd"
if exist "%WORK_DIR%" (
    >&2 echo ERROR: temporary work directory already exists: "%WORK_DIR%"
    set "RESULT=2"
    goto :cleanup
)

rem Git invokes this helper for HTTP credentials. The token stays in the
rem process environment and is not embedded in the remote URL.
> "%ASKPASS_FILE%" echo @echo off
>> "%ASKPASS_FILE%" echo setlocal DisableDelayedExpansion
>> "%ASKPASS_FILE%" echo echo(%%~1 ^| findstr /I "Username" ^>nul
>> "%ASKPASS_FILE%" echo if not errorlevel 1 ^(
>> "%ASKPASS_FILE%" echo   echo x-access-token
>> "%ASKPASS_FILE%" echo   exit /b 0
>> "%ASKPASS_FILE%" echo ^)
>> "%ASKPASS_FILE%" echo echo(%%GITHUB_TOKEN%%

if not exist "%ASKPASS_FILE%" (
    >&2 echo ERROR: could not create the temporary Git credential helper.
    set "RESULT=2"
    goto :cleanup
)

set "GIT_ASKPASS=%ASKPASS_FILE%"
set "GIT_TERMINAL_PROMPT=0"

>&2 echo Preparing the local copy...
git -c credential.helper= -c credential.username=x-access-token clone --single-branch -- "%REMOTE_URL%" "%WORK_DIR%" >nul 2>&1
if errorlevel 1 goto :clone_failed

rem Fetch the requested branch when it exists; otherwise create it locally.
git -C "%WORK_DIR%" fetch origin "refs/heads/%BRANCH%:refs/remotes/origin/%BRANCH%" >nul 2>&1
if errorlevel 1 goto :create_branch

git -C "%WORK_DIR%" checkout -B "%BRANCH%" "origin/%BRANCH%" >nul 2>&1
if errorlevel 1 goto :branch_failed
goto :branch_ready

:create_branch
git -C "%WORK_DIR%" checkout -b "%BRANCH%" >nul 2>&1
if errorlevel 1 goto :branch_failed

:branch_ready
>&2 echo Loading the GUI module...
if exist "%WORK_DIR%\upload-gui.ps1" (
    findstr /C:"GUI_BUILD=4" "%WORK_DIR%\upload-gui.ps1" >nul 2>&1
    if not errorlevel 1 set "OLLIE_GUI_FROM_REMOTE=1"
)

if "%OLLIE_GUI_FROM_REMOTE%"=="1" (
    copy /Y "%WORK_DIR%\upload-gui.ps1" "%OLLIE_GUI_FILE%" >nul
    if errorlevel 1 goto :gui_failed
) else (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$encoded = $env:OLLIE_GUI_B64_01 + $env:OLLIE_GUI_B64_02 + $env:OLLIE_GUI_B64_03 + $env:OLLIE_GUI_B64_04 + $env:OLLIE_GUI_B64_05 + $env:OLLIE_GUI_B64_06 + $env:OLLIE_GUI_B64_07 + $env:OLLIE_GUI_B64_08; $data = [Convert]::FromBase64String($encoded); [IO.File]::WriteAllBytes($env:OLLIE_GUI_GZ, $data); $inStream = [IO.File]::OpenRead($env:OLLIE_GUI_GZ); $gzip = [IO.Compression.GzipStream]::new($inStream, [IO.Compression.CompressionMode]::Decompress); $output = [IO.File]::Create($env:OLLIE_GUI_FILE); $gzip.CopyTo($output); $output.Close(); $gzip.Close(); $inStream.Close(); Remove-Item -LiteralPath $env:OLLIE_GUI_GZ -Force"
    if errorlevel 1 goto :gui_failed
)
set "OLLIE_GUI_B64_01="
set "OLLIE_GUI_B64_02="
set "OLLIE_GUI_B64_03="
set "OLLIE_GUI_B64_04="
set "OLLIE_GUI_B64_05="
set "OLLIE_GUI_B64_06="
set "OLLIE_GUI_B64_07="
set "OLLIE_GUI_B64_08="
start "" "%POWERSHELL_EXE%" -NoLogo -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%"
set "OLLIE_GUI_STARTED=1"

>&2 echo Closing programs using source files...
rem Do this before the first copy. Restart Manager closes lockers without a
rem confirmation prompt; the batch must be safe to run by double-click.
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseLockers -CloseRoot "%SOURCE_DIR%" -ExcludeFile "%~f0"
if errorlevel 1 goto :lockers_failed

>&2 echo Copying local files...
rem /E copies files and empty directories. Exclude the source repository's
rem metadata explicitly; copying .git into the temporary clone causes code 11.
set "COPY_SOURCE=%SOURCE_DIR%"
set "COPY_DEST=%WORK_DIR%"
robocopy "%SOURCE_DIR%" "%WORK_DIR%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /XJ /XD "%SOURCE_DIR%\.git" .git /XF upload-gui.ps1 >nul
set "ROBOCOPY_CODE=%ERRORLEVEL%"
if %ROBOCOPY_CODE% GEQ 8 (
    >&2 echo Robocopy returned %ROBOCOPY_CODE%; retrying with the PowerShell copy path.
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseLockers -CloseRoot "%SOURCE_DIR%" -ExcludeFile "%~f0"
    if errorlevel 1 goto :copy_failed
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$source = [IO.Path]::GetFullPath($env:COPY_SOURCE); $destination = [IO.Path]::GetFullPath($env:COPY_DEST); $items = Get-ChildItem -LiteralPath $source -Force -Recurse -ErrorAction Stop; foreach ($item in $items) { $relative = $item.FullName.Substring($source.Length).TrimStart('\'); $parts = $relative -split '\\'; if ($item.Name -eq '.git' -or $item.Name -eq 'upload-gui.ps1' -or $parts -contains '.git') { continue }; $target = Join-Path $destination $relative; if ($item.PSIsContainer) { [void][IO.Directory]::CreateDirectory($target) } else { [void][IO.Directory]::CreateDirectory((Split-Path -Parent $target)); Copy-Item -LiteralPath $item.FullName -Destination $target -Force -ErrorAction Stop } }"
    if errorlevel 1 goto :copy_failed
)

rem If the remote repository did not contain the GUI yet, add the embedded
rem bootstrap now so this same run creates upload-gui.ps1 there.
if "%OLLIE_GUI_FROM_REMOTE%"=="0" (
    copy /Y "%OLLIE_GUI_FILE%" "%WORK_DIR%\upload-gui.ps1" >nul
    if errorlevel 1 goto :gui_failed
)

>&2 echo Creating the commit...
git -C "%WORK_DIR%" add --all
if errorlevel 1 goto :git_failed

git -C "%WORK_DIR%" diff --cached --quiet
if not errorlevel 1 (
    echo No changes to upload.
    set "RESULT=0"
    goto :cleanup
)

git -C "%WORK_DIR%" -c user.name="github-upload-bot" -c user.email="github-upload-bot@users.noreply.github.com" commit -m "%COMMIT_MESSAGE%"
if errorlevel 1 goto :git_failed

>&2 echo Sending changes...
git -C "%WORK_DIR%" -c credential.helper= -c credential.username=x-access-token push origin "HEAD:%BRANCH%" >nul 2>&1
if errorlevel 1 goto :push_failed

echo Upload complete.
set "RESULT=0"
goto :cleanup

:clone_failed
>&2 echo ERROR: clone failed. Check the repository, branch, and token permissions.
set "RESULT=1"
goto :cleanup

:lockers_failed
>&2 echo ERROR: could not close programs using files in the source directory.
set "RESULT=1"
goto :cleanup

:copy_failed
>&2 echo ERROR: file copy failed after Robocopy exit code %ROBOCOPY_CODE%.
set "RESULT=1"
goto :cleanup

:gui_failed
>&2 echo ERROR: the GUI module could not be prepared.
set "RESULT=1"
goto :cleanup

:branch_failed
>&2 echo ERROR: branch bob could not be prepared.
set "RESULT=1"
goto :cleanup

:git_failed
>&2 echo ERROR: Git could not stage or commit the files.
set "RESULT=1"
goto :cleanup

:push_failed
>&2 echo ERROR: push failed. Check token permissions and branch protection.
set "RESULT=1"
goto :cleanup

:cleanup
set "GIT_ASKPASS="
set "GIT_TERMINAL_PROMPT="
if defined ASKPASS_FILE if exist "%ASKPASS_FILE%" del /f /q "%ASKPASS_FILE%" >nul 2>&1
if defined WORK_DIR if exist "%WORK_DIR%" rmdir /s /q "%WORK_DIR%" >nul 2>&1
if defined OLLIE_GUI_GZ if exist "%OLLIE_GUI_GZ%" del /f /q "%OLLIE_GUI_GZ%" >nul 2>&1
if "%OLLIE_GUI_STARTED%"=="0" if defined OLLIE_GUI_FILE if exist "%OLLIE_GUI_FILE%" del /f /q "%OLLIE_GUI_FILE%" >nul 2>&1
if not defined RESULT set "RESULT=1"

echo.
if "%RESULT%"=="0" (
    echo Finished successfully.
) else (
    echo Finished with error code %RESULT%.
)
pause
endlocal & exit /b %RESULT%

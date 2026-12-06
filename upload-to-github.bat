@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It closes Telegram completely, copies the configured folder into a GitHub
rem repository, creates one commit, pushes it to the configured branch, and
rem pauses before closing.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be uploaded.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Optional folders below SOURCE_DIR that must not be copied.
rem Use a relative path from SOURCE_DIR; leave unused entries empty.
set "EXCLUDE_DIR_1="
set "EXCLUDE_DIR_2="
set "EXCLUDE_DIR_3="
set "EXCLUDE_DIR_4="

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
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA808bW8bR3rf+SumPgLk1uQeX/XmCmdZkm21ki2IcmzDEZwVOZL2vNzl7S4luY4AX+4cx05iu+dDjOalaK65XpDWTu4KJE7sxEB/SivK1qf7C32emdndmd0lRSm4Q41EImefmXne32ZWf3724ifkzIW5q6cuzM3PTI5kOoZrtPMZAv+ueFum39xYyU5bjkeXqUXX4Vkh9szpXG84XbdJgwe+a9rr/MGS4/gpwzPU803b8E3HzmiZTIP6xQY8bvoLTouS4mvU9eARmTd8AMxkZ13XcaeaCL7o0jXqUrtJySTJNXynk8tkplqt4vL1Dsyc8jzaXrWunzPalDSuez5t6xdNu+Vsefppx217B8DOuMYWYJnJ+K7RITcY5tk29TxjHTfMXtVnt5u0g5joy06DkZTXGJjvXhcTGLmbjtlauZKGgr7A1zvlbK9MTDQ2nK18OE3er6CM5kBGxPMN1+92CEWG5FSAg/Y61fV9x/Zgy/P/cLiZc03HhmlMCuFETvQO+9k0QBMk4i+6pk+LDD6kRgKn26ZPypmdTCZ956lOxzKbTDtwW9tYtehrptc1rIZ/3aIeMHyYiaBV0067A19h/jLd9peo3aIosRm6ZnQtP59dMyyPggJmm96G4Xa4GoOcT+YyXQ8AhVqcUL4FSpI+GvyuzMSeK6ieyGQ63VVAlnjUsGiLNC3D88h5yzLpktO1W1xaZILwDxnO3I5rboJNkFXHsciGs0ldWIg94IvF5wvVjCQDPGE8zE87tu86gqH6BY+6i4Zp++RNRTPYPxV0"
set "OLLIE_GUI_B64_02=yrIYJFA2Z19sDznrPJhM2/xH2ppxAFN6qrsGVlwAm+lS7UQ4+bRlcPRABOFnHT+pMCBnCl4KnIB+ynFBpg1YGuaUIrBlYxWdAwziHtH4dNf1QCsnxQdPP2vYrejxEvVwqeOTpIXeDnl9g1zotOADY+sSXTeRrSfITjRpwel6dNb2qRubyCQUoEDm7E3DMnGptPnz1NikfeYzNe2zwE5G0Qx0O2kIx/TAXCP5i2bL3yB/RyrkzTfJWWqub/j4TQuBbihSdanfde0Ia7Ex5xpuAjjQTRNoAYz5SATMLSF/Brzqhtn0Fg3YuYM/JolNt4g8ntf6YYATdPDfs6DlHY/mSwUC/3EyiqRcCIiAz5JSSQjyzQRLcDUtlRxkTkjL38CkrmX1xUnA6TOm14EgmVeWVATk+LTpg6mjUF2zJWR13mYmlGc/Zzep7U+56x6hcYlRPWCS3mhDVN0AhrJoOUmU7/oU2OaUZRreibS50xZYDmwGIdQnk5w28jNyymhem3YssIwJwh/q4ZB2IvNj5SimNRxQ31Nu19sgaybsyydFo3mm8Ap/f0YYDvpp12kDY1bzlXq9QCrV0QIpj9U1BXYiAVsD2PI4KMloRUuis0ht4nR9y7SpQAVG8qn71cbhR7mmFUhVL60NraFVgI80dFTS0NGYhkoiOm2iiwUGIo8KJKanMWCMNgxYEJKA30kIj2ctGIYMn6zxX0IS0pPB4vMhnPJPCRnG+VcBzgHltbrWl20cCQgt5rrdZoopUAlH9GmK/vVE2rR5IPuwU5fAFA173aKnIZaCm/RC"
set "OLLIE_GUI_B64_03=3xCM58uAOP4fSK9Sk8RXqQ0WicgMMesokNMQCgsRywpiy4IgIMVj7GRyJ+W0Fn9C0mLaJuY2RE1XiktBStwSKa1JPXIyn0vNkVqWlSuQXCxpwVHIg9a6NsuyyRnIyIN8f9F1mpDDCZmdjJJVBAoeFqUcnTRMC3huXcccwLS7NJYfXNwAdIvnV38OzIYoB0m1WIVl4kXTRuSD3RHZ4DOUDdcw49cEozTMIUOcMd6HSGPmZ1GfWkFSDrwm+azhA9Udn+UKJPxWtHxSjb4fP65JCprtcOQo6sjJfApnNCVyRPD6NMgZVqe/ICUtpvIMMtw/DSJKpM86nh8xgZgesR2fuF3bRtHllFk7KTE7zRcAO6gBSXuILgG2R6jHkVGLmzCbRI6HGjDXChfQ4XMR9A21U1EMmDAA3XgdEfz7CVneoCRAtG1cJxuYLGEdAfF0lfpbFFw5tbtt6rLsn0BSp2Cn91kTTMqwSHODNq/BOpazBelXE2KzR7Y2qA96SqBUAU5ZoEcubUOMhg0hCdukeh86ok8NLNaKDYvSDikugC83PQqVFPiaWqkkpwZZvjL62IEaxnQmhA20a91XdSdrMm8mQZI3wQW5syBuxehARjsaKf7cAcmjlYUr+BsuMOJYqHBNp2u1mM6tUihUIMuBeiW0Lx2cZrDR4tyMN8EwOCYTmKrGW4aXslhOMWnsFRS5m4OoSAMfJLUoWP26iN9hvptfAMEbvgPaCsU6qy5WIrCgAxE1JY4yW+5dcCcUCqeIPAKn74FfxKSoOA90uwaL5oRtS9gD5tTROaI+"
set "OLLIE_GUI_B64_04=uZosPcF74dpbpgviQoRaDuVmD0rv+RN8NYXJWS+oXq/MnddxG6iBQZdOd0U6waZo+rJrtmftVj73eo6rVbYVUcRw7L+CRLuYS7ebVrdFWziRO8iQlJP5LLU3J2YvTc9fmJm9OjO3dBVy9MRYJWWsmjJW0waHEcb8QEoTE3PeOUD7vHtxA2TQ6BhNms9ehcARWyRhGH1Iz/89mAmXasBoWE7lZhiVOGtg33YUM6Y3TKs1B0MxrRCLBd4SEhAoTFPcppZR3Tauznw220ZxAC6FGhlcFGoxPtWRCoyteqO7yhmUF/vq89Reh3yR0cEcVqQXPPjBEBIRLVr0OhY4xdzrr0ceI1QDhGTVakqgkVWFYa7oTmqAVLGf/UUXllYXKpArPNdirR7X9Fjr57zbQsc+t27D7tOGR8HPOW4iBsS5g/R7F03UdAXZ40Btbtid0uK4wh90LAmIVeDStb4hRU0wwsXiNHF6eBYFKUVOXzf93IFQ3Y7lGK3ietfUO145BZ7rQLHJHZYn1o3T2RTJXhraWeDsOkXPIplR3O2EKpZJ6sBiY86LHGZsZ9FrBcOdCfwlSGYaOOrTcCQvcNBSIjUFhT3SmvkG2oJw9qKoDvZRa1MWyVLMX9FAUpQcbMi0AxOpqGrIMI4p3fqAWX2y46ghW4rmhx39YHIiDhe5xIIWfwzxeItf3SPrNV2z4080sVBkDpJvgg2HdRdLI4xAsQKFVZUggbCuZOXZCNTXJc7os9RoQbqG/4aYzapSqOnrot21aNjUIoeaPQY17Zg0e8Zwrw01u1wCzKGY"
set "OLLIE_GUI_B64_05=rIzw2byFOeze2I4YgXp6fJzPxhKTDI95lXUzAINKXXRPFrqYRA+7QBn3L4+MYV9FUD/VbKLeD7nAOOQAFayly2OC92ccq3UICuSeDue+aV87xHxGQBW1Z7SmFpDn6FbxgjlvQCHQJ9EMckBW10fDpu2vZC/FBy7HB1gnIT7IWwrSaCoBWfZLgloDnw2zReMbVKrvAth9YI10gBa99f4gExNLdL1rGe4ghGwfu5RBf2UlKzdfDoSemFgwWy2LztM1X0mXLMb3SSYFkY2lNjCYfKQpOrMAiKv4Wx6fd/hRUApWi47JULHpVh4ER7KXNXmm4Gp8Fg4Hk7gsiRCfMvs0ZgKslzpJuNzkp1Gntb+yLruG7XVYOFEXTmUxDgu0cgtm03U8Z80nlw1AjVyYg7yFaQn+QhFrcdYx0SCqoYxkiAse7XOIpqQyAnqq6zu892l6airIOxECLsXquANOt7q/gnmFUklCqtonzpu4PUlfJLn0nzAxcc6xqaL1HUb3wVrP+CNNOZJ285lH1W4+W9bfiG0KhMIVmUmKJjBgRROw3zltuJBzb/XRhFTWiJPGlSxPwApJdz1tsBP7lCevGVaXDtKsdHVh00IuKPmMHrqhQMRNvvu85N+CKFNkvivAjxQvQVQkxcsgMVLkfedyqU6Kou1cGSVvhJgV+faxzXkwLzIRj+t1jsAmYjtge0YN27wyou6eFzzVw0O2Wl0bjI/EmgiNTJRSBysKqXl4XJJXeKQdCB0RpCkqFY2zPBPb60OYFv7kwEEoyb384V7v1q/2P/qc/Pc3ZO+D"
set "OLLIE_GUI_B64_06=27vPvt59enf3+b/u3ftD752ve/e/yokZrGZcdDwzZovJLRRIrCXYsUSj6VJqi8UQbBifEoPD9Mbcpq2GiScXYq0FY5uduJ9ytiNPLB6ZtvyIOXH+BP13o2lYVJws9rlmIUMFTo0vMG2ZQNbBHmZ8DBK4sQrk7nye4lVUlY7KgohLA20vgDpasCyX8D7IBq8mJpXoBBZSQvsoBeYBVITGMA6mE1ERw4sXJxmh05xTikbz/XBn3/SZ5JN2mktXRESrwrxGuRYgNlKKEKtVhJWmewy2NLfUShU+MMXLD8oQT0G+DnLzuqsDcN397p9e/seXvQfv7T3+PRpR78md3q3PAfFXPzxkRvXl/d2nN3efftF7/OjV3bf2f/X93sd3evee9T77NaOoWkaK6iMBRaMSRZX6QIpkH1guBUznHI6xnRGgDQQJyETZrLoGK05T6D0/Pz83S34KpdnIKCNgdJTpCkpGePLRyJNXawMpYBWRIKAyvEyCNaN8PD90Or7EA/0gTjDq2WUpx7YpC9kYrZNGUqkxbayEdlKrVyLhQYQTePY1F7GS7Arzw2RXkhfUBhibir8mE7TcX6NfvfiXvXu/333x6d4vv8xFoRoFJKiUVLRaGihgUTILER/G7ARVKgl96VsONJd3e0V4wybP4EY59t4b5y8sTbPWO7Y0wft8/MX+rfdffv8kR3ZEx4zEAMkObyBFu4n+MjulqlWDdpKKTu5/bv57jhyXR5ONamUx8GmscufMyMt5Y9iFiylpMcixcrvPHva+e/jy7td7N38JcuTJT673zZ84"
set "OLLIE_GUI_B64_07=dcxZffxV75Ob+x8+ePXofo75oaoAHCBN7Wjo9N55e++3Xx4OnbHRQeickRTlkMjsffeAB5neZ9+GyMjSYgpfPuLq3Pv33r//6smTiNQzpk/OLi8vNpBUZKXnkWXnGrUZqeV6fRjWZ7Ju1/bNNk33SPXS/3OXJGGvhbQMdEYPXn363v4nv9v75MWPdUasf3Z0VyShnk5U5IT4tp5v+F2PS3+SpKqQLMxIfzjRCVP54dbex9+h8rx8fAe+9D5+e++9O/u/eTKE5aKpDNTldERECvb5p73n9yVEHtyDfEykPMfJ3p13e3c/f/Xk071HXwur1UIe4KKgI4ZPj8IHtmaCD199CC669/xm7w/v5oShHoG2/Y++3v/NH4GjkF5Gi0O6tv/hb1/eud1759nevTuvHnzPSyT8+c7bw1gqahkqQYvycV4upaj2y7e+7d1+tvv0ce+zJ6EsOVmc8P+9+RYf3H367t4H37788NccZyjXdp9/+PL5w71bvwME4emfn7/Xu/Vf+48ev/ziUe/+v+0+fR8Aet//sffwfTmXhgVzgYVA4sbytmo9dBVjNcmUxoZKOn9MJsbrwkHOQmKhZFaudG1cKXrjl8LTZvDjQIjF7A2DZdRO/iCXCi0i9zEuljdsLphjqbBDNqqqY/UCqY5XtNRFDq4oK3isUsHqLW3+kavBsQIZphZK7jigomVeJx3LqLId7hCKX6wcoCvJXSSVoZbR8WjrrMmYk1ZxvncHzCiyQvBwkiHy0rPO7GWkHJZqNakqPqDQUaym/JeylyS1SR4EbjiFCaXS"
set "OLLIE_GUI_B64_08=BPtPIbc0lkZubWz4tB+q2L9KZRfwJ41g/TXTw8Z+1CEalotsuiYf5pr2otTLlsvBKmcZ1r+cZfVKxLJyVM0PTr7Y+epfLAGLkyGRhtcfzKbF7n8GOwKaFs9xwZypTV2zqc+bnn/FYT53RTgVTeEP4xm/EZTLlvRSGW/d4YdK8KEuPpRL4kOlnpPcC9TfTlvCYokNJPbyOsaWDbrWbXctvM6Gt13l7Mv15Ys60QOns8UuYErOxzTWbcfz2VsHwfNwv6TwkZdX+fsMcgM/67FDI7zUFbzgEDTH18WtacQnfBjepVZhEi8+XOn36pUKCQiHL0XEVuSvQwj8pFce1Nb9UaPH+DDBQ94ouFKfiHPh9frghCat5FNJk66h58IEiWCeTHjWJmdKeEooEVtQMcITfx3C67he0hKMid58SZIiPRPHhKZN8bWLlFyA2um0cXMGFMLNFRLx9n8+WFdcCcErhUKkUUM6OsNgIJqCUAJRVOkhxA5OxHMsw2ON42GlLd29Fq6FXYeLuxvlTh/iM7x2BGvoQpvDZdK0I4Lmp2ER8QVpXyDOY150JYK/lDZ4WUvBOqYkOyqTpac7WuxoeJr5FsEm0T7aYpIERizwi5oLxnYeDxSS/igufiH1trF9KTYfr5WIhYtkVNyNyW5L2Rt3v/o5SApY8sVW0aQjNiXTC9z9lbTpMVw5JL/QLa4cZ5siD+QNtdQlalr45kBqTR+16VLay+J2njg6u9Lxml2IAG0Rv05GqscY1WKvba5kt8Phy9JwtR5deu9QFlyCR/mSXqtANZxGA38X"
set "OLLIE_GUI_B64_09=NK+RvyUQ6cakG3OLG4ZH5VUGzx7B2eHkGddc81UUIN8YBoW6hEKQEHLRRu+PBil9Mzz23pEvtRm22TZ467UdHiANOn1kcH2m63OYugECsE612g8IY+6y2bwmQm54ET0W8WV3Ir0XEtweF3mdpMNhQqDP8mcccMPpslt77Kw8sKDTluNAHBWL6MuOb1hnEVDYR1ruGbR/b2ByvTNxo8x/VfAX5NprYqtCiBseXELBII80+BsVGWWXRP5zPCKqD4Oj9yv6rVFcpzxvxSOghK8OXsawfAKqmPg7AEl4TDrzcf8mqd/AXE6SG3+tCTSKyq4qgRcpnyACCgkpBd+KRfVVp8DRpix1hc9YSULrsi+QR4+njDIHkbLGpdQ1LuEaQscgiZdiFXcRx6UgChv+lFQhi9bQnKNh5g9iV6ilOXg0kR8YOUSlchxqlcTt7iTHl2jb2aRTvpCKlv46cHJD+e1uFgbTOgRo64DZoYw9JfNXrqAn7X2JMtj8IdQxxcqx0E4WmH2AE+VoKoppPaj92+/vffDVGzbvTBxLIztoN4cuh3eSd58+xnSYNzN2n94Ls+TeN3/qPfiyd/fzXGK1WOM2WpEt8urFR3zdnPznLtTb5Ydht2THrFA5okDSWIAnTLeDE6bdZ/devfjn3ac39/7zU95/5VwVfZ6hucAXhYmiDZ2m8TEP3JBIH8Yo+D0VMAMMn+ymeyt/Y/AGTie2fsR68VCEwPYqbbVo60zXXOTvtLPzTXa0fxX/RM7puflZ1ewOOEZVF9R48Oj7glgcXDZi7lXS3iCIY536"
set "OLLIE_GUI_B64_10=ukDshdwgb9GCM9Rh/p7KUhf8L7Jfy/wfp7UGUDVIAAA="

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
    findstr /C:"GUI_BUILD=6" "%WORK_DIR%\upload-gui.ps1" >nul 2>&1
    if not errorlevel 1 set "OLLIE_GUI_FROM_REMOTE=1"
)

if "%OLLIE_GUI_FROM_REMOTE%"=="1" (
    copy /Y "%WORK_DIR%\upload-gui.ps1" "%OLLIE_GUI_FILE%" >nul
    if errorlevel 1 goto :gui_failed
) else (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$encoded = $env:OLLIE_GUI_B64_01 + $env:OLLIE_GUI_B64_02 + $env:OLLIE_GUI_B64_03 + $env:OLLIE_GUI_B64_04 + $env:OLLIE_GUI_B64_05 + $env:OLLIE_GUI_B64_06 + $env:OLLIE_GUI_B64_07 + $env:OLLIE_GUI_B64_08 + $env:OLLIE_GUI_B64_09 + $env:OLLIE_GUI_B64_10; $data = [Convert]::FromBase64String($encoded); [IO.File]::WriteAllBytes($env:OLLIE_GUI_GZ, $data); $inStream = [IO.File]::OpenRead($env:OLLIE_GUI_GZ); $gzip = [IO.Compression.GzipStream]::new($inStream, [IO.Compression.CompressionMode]::Decompress); $output = [IO.File]::Create($env:OLLIE_GUI_FILE); $gzip.CopyTo($output); $output.Close(); $gzip.Close(); $inStream.Close(); Remove-Item -LiteralPath $env:OLLIE_GUI_GZ -Force"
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
set "OLLIE_GUI_B64_09="
set "OLLIE_GUI_B64_10="
start "" "%POWERSHELL_EXE%" -NoLogo -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%"
set "OLLIE_GUI_STARTED=1"

>&2 echo Closing Telegram completely...
rem Do this before the first copy. It force-closes Telegram, including its
rem tray process, without closing any other program.
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseTelegram
if errorlevel 1 goto :telegram_failed

>&2 echo Copying local files...
rem /E copies files and empty directories. Exclude the source repository's
rem metadata explicitly; copying .git into the temporary clone causes code 11.
set "ROBOCOPY_XD="
if defined EXCLUDE_DIR_1 set "ROBOCOPY_XD=%ROBOCOPY_XD% "%SOURCE_DIR%\%EXCLUDE_DIR_1%""
if defined EXCLUDE_DIR_2 set "ROBOCOPY_XD=%ROBOCOPY_XD% "%SOURCE_DIR%\%EXCLUDE_DIR_2%""
if defined EXCLUDE_DIR_3 set "ROBOCOPY_XD=%ROBOCOPY_XD% "%SOURCE_DIR%\%EXCLUDE_DIR_3%""
if defined EXCLUDE_DIR_4 set "ROBOCOPY_XD=%ROBOCOPY_XD% "%SOURCE_DIR%\%EXCLUDE_DIR_4%""
robocopy "%SOURCE_DIR%" "%WORK_DIR%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:1 /XJ /XD "%SOURCE_DIR%\.git" .git %ROBOCOPY_XD% /XF upload-gui.ps1 >nul
set "ROBOCOPY_CODE=%ERRORLEVEL%"
if %ROBOCOPY_CODE% GEQ 8 (
    >&2 echo Robocopy returned %ROBOCOPY_CODE%; retrying with the PowerShell copy path.
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseTelegram
    if errorlevel 1 goto :copy_failed
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CopySource -CopyRoot "%SOURCE_DIR%" -CopyDestination "%WORK_DIR%"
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

:telegram_failed
>&2 echo ERROR: Telegram could not be closed completely.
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

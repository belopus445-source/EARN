@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem upload-to-github.bat
rem Double-click this file after filling in the CONFIGURATION block below.
rem The GUI is embedded; this BAT can be compiled as a single file.
rem It creates one ZIP with the source folder structure preserved and uploads
rem that archive to the configured server over HTTPS PUT.

rem ===================== CONFIGURATION =====================
rem Folder whose contents will be archived.
set "SOURCE_DIR=C:\PUT\SOURCE\FOLDER\HERE"

rem Optional folders below SOURCE_DIR that must not be archived.
rem Use a relative path from SOURCE_DIR; leave unused entries empty.
set "EXCLUDE_DIR_1="
set "EXCLUDE_DIR_2="
set "EXCLUDE_DIR_3="
set "EXCLUDE_DIR_4="

rem HTTPS upload server settings. Run setup-http-upload-server.sh first.
set "SERVER_HOST=195.170.163.58"
set "SERVER_PORT=8443"
set "SERVER_USER=root"
set "SERVER_REMOTE_DIR=/upload"
set "SERVER_ARCHIVE_NAME=source-upload.zip"

rem Automatic HTTPS upload password. Keep this file private.
rem The same value is used for the archive web page and upload endpoint.
set "SERVER_PASSWORD=14888"

rem The HTTPS endpoint uses a self-signed certificate. Set 1 for first-run convenience.
rem For strict certificate verification, install a trusted certificate and set 0.
set "SERVER_INSECURE=1"
rem =========================================================

set "POWERSHELL_EXE=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
set "OLLIE_GUI_FILE=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.ps1"
set "OLLIE_GUI_GZ=%TEMP%\ollie-gui-%RANDOM%-%RANDOM%.gz"
set "ARCHIVE_FILE=%TEMP%\server-upload-%RANDOM%-%RANDOM%.zip"
set "OLLIE_GUI_STARTED=0"
set "RESULT=1"
set "SERVER_URL=https://%SERVER_HOST%:%SERVER_PORT%%SERVER_REMOTE_DIR%/%SERVER_ARCHIVE_NAME%"

rem Embedded GUI/archive helper, split into short lines for Quick Batch Compiler.
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA808+3PbRnq/86/Y+jglUZMISUmWLNdzlvWw1UqxRqRjJ47HgciViDMI8ABQks/RjC8XX+I8HPfSJpPXTXO9h5vWTu46kziJk8z0T2lF2f6p/0K/b3cB7AJLilJy13oSiVrsfvu9H7sf8SNy5vzildPnF5fmTk7mupZvdYo5Av8uBVt22Gxfzs86XkAb1KEb8KyUeuZTK6QzfrNtb9LoWejb7sblvBhd9bxQ/2TFCtspeOe7jme1zoZhN7UEh877jm40oH4KCg4vugFt9nyaM3K5Og3LdVjSDJe9FiXlZ6gf2J5LlgD3IMzl533f82eaIYyt+HSd+tRtUnKSFOqh1y3kcjOtVrlxrQsrZ4KAdtaca09bHUrq14KQdswLttvytgJzwfM7wT5z53xrCzDP5ULf6pLrDO18hwaBtYEb5q+Y89tN2kVMzIZXZ2QWDTYt9K+JBYzWTc9uXb6kQ8Fc5vBOe9uXp6frbW+rGC+T9yspowVQAxKElh/2uoQiQwrqhP32Ot0LQ88NYMtzf3+wlYtNz4VlTArxQk70DvvZtECsEvEXfDukZTY/pkaaTrftkFRzO7mcfueZbtexAabNt3WtNYc+Ywc9y6mH1xwaAMNHWQhaNet1uvAnrG/Q7XCVui2KEpuj61bPCYv5dcsJKChgvhm0Lb9b93o+U6xThVwvgIlC"
set "OLLIE_GUI_B64_02=LU4of0VKoh+NftfmUs8VVE/kct3eGiBLAmo5tEWajhUE5Jzj2GCQPbfFpUWmCf+Q48zt+vYm2ARZ8zyHtL1N6gMg9oADS68XqplIBnjCeFic9dzQ9wRDTbTRFct2Q/Kiohnsnzp1xnHYTKBs0b3QGXHVOTCZjv0z2przAFN6urcOVlwCm+lR40S8eMGxOHoggviziZ/UOSBnCo4QnIB52vNBpnUADWsqybSGtYbOAQZxj2R8tucHoJUnxYfAPGu5reTxKg0Q1NGTpIUOFXl9nZzvtuADY+sq3bCRrSfITrJo2esFdN4NqZ9ayCQUoUAW3U3LsRGUbv0StTbpgPVMTQcA2MkpmoFuR4dwSg/sdVK8YLfCNvlbUiMvvkjOUnujHeJfRjzpuiJVn4Y9302wFhtzruEmgAPdtIEWwJiPJJO5JRTPgFdt280AIwvp4o+TxKVbRB4vGoMwwAUm+O950PJuQIuVEoH/OBllUi1FRMBnSakkBPlmgiUIzdCSg8yJafkrWNRznIE4iXnmnB10IQ4XFZCKgLyQNkMwdRSqb7eErM65zISK7Of8JnXDGX8jIDQtMWpGTDLrHQjZbWAoi5YnifK3OQO2OePYVnBCt3bWAcuBzSCEhuQkp438mJy2mldnPQcsY5rwh2Y8ZJzIfV85imV1D9T3tN8L2mTdhn35omS0yBRe4e+PCcPB"
set "OLLIE_GUI_B64_03=XPC9DjBmrVibmCiR2thkiVSnJgxl7nRm7jjMrR4HJZmsGVl0VqhLvF7o2C4VqMBIUbvf+HH4UR03SmTMrKyPrKFjMD/R0ElJQydTGiqJaMFGFwsMRB6VSEpPU5Mx2rDJgpDM/J2M8HjWgmHICsk6/yUkIT0ZLr4Qwin/lJFhmn814BxQPj5hDGQbRwJCi73hdphiClTiEXOWon89oVu2BGQfdOkqmKLlbjh0AWIpuMkg9g3ReLEKiOP/kfRq45L4auPDRSIyQ8w6SmQBQmEpYVlJbFkSBGg8xk6ucEpOa/EnJC22a2NuQ9R0pbwapcQtkdLaNCCnigVtjtRynEKJFFJJC45CHrTec1mWTc5ARh6VFCu+14QcTsjsVJKs4qToYVnK0UnddoDnzjXMAWy3R1P5wYU2oFs+t/YTYDZEOUiqBRSWiZdtF5GPdkdko89zNLiKGb8hGGVgDhnjjPE+RhozP4eG1ImScuA1KeatEKjuhixXIPFfZSckY8nfR48akoLmuxw5ijpyqqjhjKFEjmS+OQtyBuj0p6RipFSezYz3181IEumzXhAmTCB2QFwvJH7PdVF0BWXVjiZm63wBsINakLTH6BJge4J6Ghm1uImzSeR4rAGLrRiACZ/LoG+onYpiwIIh6KbriOjfj0ijTUmEaMe6RtqYLGEdAfF0jYZbFFw5dXsd6rPsn0BS"
set "OLLIE_GUI_B64_04=p2BnDoAJJmU5pNmmzasAx/G2IP1qQmwOyFabhqCnBEoV4JQDeuTTDsRo2BCSsE1qDqAj+VTHYq1cdyjtkvIy+HIbKl4Pfc14pSKnBnkOGX3sUA1jOhPPjbRrI1R1J28zbybNJC+CC/LnQdyK0YGMdgxS/okHkkcriyGEbR8YcSRWuKbXc1pM59YoFCqQ5UC9EtuXCU4z2mhlcS6YZhgckQnUqvGWFWiAFRSTRlZAwe30WrSF5xSRE5KOQVgBu4J/AwC/uAySt0IP1BWqdVZeXE6mRccSCEo4EC6AICr8Li2eMzGcQvkIey/0RCRmKyQh8PnmEnU3MDaACMYUEcTwopkN3+7Mu61i4fmCIXNG8qaninnqbk7PX5xdOj83f2VucfUKpLSZsZpmbEwzNm4M97pllGfEkenpxeBpIPacf6ENoqp3rSYt5q+An00BSetRxqzy6z2W2A1gZPHvQNvKLG2MmATbGBkwjMsIaiCPdZvyFRleD3Y4iY/kazU2rcaYBg3C8mIQ6SQj5AdRyeSsjQ17jL+XLl/OK+ovK23iwak0hblxZY2RKvvYVub8T3tQVKprS+QSz1vYsYlvB+wY5ZzfQie5uOHChrNWQMFneGqSzkEyfxdcsNFeFJSOEhDFqMANbdnJGZfJkxT5YZGsCOtpulXmOZI40PzhvEfp0Kshh4GciEUpWZooGWaS"
set "OLLIE_GUI_B64_05=RaZiTLHKS2CLvuVwc2GsZA9YToi5FYYjX+GYcN0iM2zZPmgRItTyKM8aIGYG4TSHpvjo/xMfyCZSxcFHEVB1+2VGvYCUIDGIVxKTZZwgUEGBWV6ErGvwguGJi+DW8FNkYCBquQ+ROxLzQRZgBUj5EyEbi+svGBCFyAksdSNnFT1SBtVsLbMaBYxboP11oeJVbVliReqYWCzDUwZYyq8WwMb0s2aamLjAvFVqtVgCoJ9Xh0oGwT3tudTI4CywlZnznN0V5gyroGZLoa8Qm91SD0khSV0UnxEn+RXIJdHT2bbttDQaJdQ/UqZVvOwINFplaFJy3IE5craVrnTQxSERVnGNiVbLqynVjlRj08XTpqjZUqFQ5YlPHVAQrnXKfma9t8Y9XcpBGMz8WYjIBuZ8FyMHAosBl4OuA6l34fnnC9m6iW3JyYPKqdBjl1LljZ5tdoNqAcNTBLLc5G4yIAVzww4LB6BYQfBndpftp6Do064DiRJDEvLnpwZhulJfDBJ3rcEgdv7RPib4SR5JAaoxMO2JsDp6MrO7Ptfht1KRjZhc3+dd8BfFCJhxOI2gCATZMwx2KWOC0uclukkd5pJCu2M5KQ2x3W4v1Pi/eILXC4fP0JewKcAp14i+q6hqeJY/ma0ZL0zmWo2hGwL53WsNr6hAMIboIStXnWsDVIjRDIk9VVEaqD7ypOT8egQ1"
set "OLLIE_GUI_B64_06=Sm0mUTRwL5nqUbfa0eZ7WR6k0BEamEYl1szs9jv7gNLTpj4dCHZHyUnBD2xSP2x45dme78Bf6/bGM5bTU3PTOFtkj0TwEYlu4UgBMmr+xFzlLqjIEmz0Q0YydIQNHQGfdxQXKWgsupveVSjJ8X6eec8fJjVWGg0OAyBuITjU4rjTQOk2iDsNDpRuRyVDknEvUWtdl2xHMzM5tnhwRFJe3Hd40Q0cUAusfaYH2gqgcLbRWKkTHhlJS8pubTzpiw5cxOFhVAIAl7CMZmmN1+ngIRoOmXR7UDoMYTYItjy/xf3e5nR9fvWZ+dUrKzP1+oVzq3MjEh1BMdQKgoltJdkB3bE4RlLoi5YXMLuus1W81pQOccWUFc9mF7Xg6ld7ENcg1i7igNetU3/ThpzVXLb8oG05rIMgAdXwTtcbq8UUUomxZ8OLzJsRNlsJ/aijhO+UQlnnrvTxYITNnoPxBZ/SkXba+T5S1OljzBg8A0SL6frepg1ZqUYfuYvMlKUN2ulioMaQrG3AyTfZQrwc4sm6wqJioRcwLUBfWhzslLmBoQOdZl43IdEopQHyLHTdZu0L+8CNfIMGDDPB/ZajlzBSvThx/IocXiZgySzBnNEWEwsa1ZIyIVa9zTgOW1iUpFJSQEJ2h/dd5vnGwtQ8uJgW1xQs0UQRZeR0Fxs8AOHxcdim5LnFFXZDTrjGrJxv"
set "OLLIE_GUI_B64_07=SDccf811woxuvsrrlg2huhywCyf80Pa2yqw7Cv7guMlqpPJpaabemL+42Jg9NzfP4n3mDkZ4eEV5cUsKqgvZOfOOvJ2piVfxCsQjB8heBgWhBPM0ZoOPMiSj0Z5kpO7mNKJXnHqcR7M8hvFNaTiMEBtw+5Y0fFWS9XJTYrQ+e1gnznykNkVSls9p5DZF3TZJr2K0RzbrKUebycBIGcyLRC2N8Be6gLiXkZQj+5pWGxlVFPJB07e74XQTr8OZB+I4YFvFho8XwOjTUtew7O4cbCa+PWeX0MdKZKzCbecsREBAAf+NsJrdvR8vkQnR1LNiudQhB1o9VSLjU9LqOcu/OtLqagUwHwcIx/hq3qg16t7YdHFsskSOH+er0bGQ0TEfYz0bgEFtQvSILPfwqnBUAFXcv3psCrtHBPV4nuWGowI4XoW9sWOgOiV4f8ZzWgegQO5c4dy33asHWM8IGEPtmRw3Mqfi5+0law1UQZ/0R/k0615IhiE3uJy/mB54Nj3A+iXSg7xxQhrVEpBnv6RZ62CksFq094FKDQSAPRasXRBmiw7CwVPwUHKj51j+MIQgE3LDuIsEahupxWTf2dPTy3ar5dAluq7eNDqM7yeZFMQlmrZNg8lHWmIyCwB/jL/l8SWPN7xqsGLpXBSBL0KwftaQVwquplfhcLSIy5II8SmrF/DChnWMAVLsg/w0"
set "OLLIE_GUI_B64_08=6ScbrKwN33KDLms2UwFrWYzDAq3Cst30vcBbD8mzFqBGzi9Cqcu0BH+hiI0065hoENVYRvIM8OsDWoWjelOePdMLPd7hZbNDS37zJN9FsXkaq+MOWG91fwHziqWSnalqn+iq5fYk/SHJZfACfpavaH2X0b2/1jP+SEsOpd185WG1m6+W9TdhmzJD4YrMJEUT2GRFE/AmaNbyW6uQWeo1Qcsa0U+NN8VoMaWsu561uuqljXqKNEyz9OrClsVcUPIZM3ZDkYibfPclyb9FUabMfFeEHylfhKhIys+CxEiZd9dVKxOkLJrrapPkhRizMt8+tTkP5mUm4uPmBEdgE7Edsj2vnHDz2jF196LgqRm3Eo9PGMPxkViToJGTjtgFRCG1AJtCiwqPjH1nJwQZikol4yzPxCbCEUwLf/LJUSgpPPr2dv/mL558cJf85xdk751Xdr/+fPfBa7sP/3nv9h/6r37ef+uzgljB7m1WvMBO2WJ2C2UmXqmx5st606fUFcBw2ig+JTUP0xt7m7bqNvZnCljL1jb7XsFpbzvxxOKR7cqPmBPnT9B/15sWv8kcuL0yK3JqHMCsYwNZ+3uY41OQwE3VIHfn6xSvoqp0UhYkXBpqe9GswwXLagW/9dLm1cRJJTqBhVTQPiqReQAVsTEcB9NJqEjhxYuTnNBpzilFo/l+uHNoh0zyWTst6BUR"
set "OLLIE_GUI_B64_09=0aoxr1EdjxA7VkkQG68JK9V7DAaaW2ptDD4wxSsOyxBPQ74Ocgt6a0Nw3f3qHx7926f9O2/s3fsdGlH//q3+zbuA+ONv32ZG9elbuw9u7D74pH/v3cevvfTkF9/sfXirf/vr/m9fZhSNVZGiiWMRRZMSRbWJoRTJPrBaiZjOOZxiOyPAGDolIhNls+ZbrDjV0HtuaWlxnjwFpdmxSUbA5CTTFZSM8OSTiScfGx9KAauIBAG10WUSwUzy8eLI6fgqD/TDOMGoZ18J81yXspCN0TprJLVxpo212E7GJ2qJ8CDCCTwHmouAJLvC4ijZleQFjSHGpuJvyAQ1Bmv04+9+vXf7d7vffbz3808LSahGAQkqJRUdqwwVsCiZhYgPYnaCKpWEgfQ1Is3lHQcivO1/Xs3uK86dX51lHZN4ag3e58NPntx889E39wtkh1CIJtgrq04kOzmpAYodeUpNUONxF5SKTuG/bvyeHSFLyzLNEgow8GmscufMKMp5Y1l8gSetpOUoxwI63uy/9nH/vbuPXvt878bPQZQ8/yn0v/gTJ5D5qw8/639048n7dx6/+1aBuaIxMXGIQI3DYcQ9ehodPO4FRB59/fber1/e/e6jR//0HkNkanIYImckLTkoY766wyNM/7dfxmjIomLaXj0skcz199986/H9+wmR/PwYyERq+7dff/TwX/tv3GR0"
set "OLLIE_GUI_B64_10=VicmRuF4Lu/zOx29L5qo/D93RhL2RkzLUDd05/HHbzz56Dd7H333fd0QOzk7vBOSUNcTlbgfvm0QWmEv4KI/SbT6IwszUR5OdMZgv7259+FXzEju3YI/+h/+cu+NW09+dX8Eg0U7GarIekRE8nX34/7DtyRE7tyGTEwkO0fJ3q3X+6/dfXz/4713Pxcma8Q8QKCgI1ZID8MHBjPDh8/eB+fcf3ij/4fXC8JKD0Hbkw8+f/KrPwJHIbFMgEOi9uT9f3x065X+q1/v3b71+M43vDjCn6/+chRLRS1DJWhRPs4LJY1qP3rpy/4rX+8+uNf/7f1YlpwsTvh/33iJD+4+eH3vnS8fvf8yxxkKtd2H7z96+Pbezd8AgvD0fx6+0b/5H0/evffok3f7b/3L7oM3YUL/mz/2335TzqIBYCGyEEjZWMY2NhG7iqlxyZSmRko3v08OxivCYc5CYqFkVr70tXil3E1/6V23whTdewX2BoUGaid/UNDOFjH7CBfLCy4XzBHt3BGPqMamJkpk7HjN0ALZv5as4YVKDes23fpD14FTJTJKFZTdcUgty7yOHsukph3t+ol/cXSIrmR3kVSGOlY3oK2zNmOOrtZ84xaYUWKF4OEkQ+RF5wSzl2PVuEgbl+rhfUocxWqqfy57yVKb5UHkhjVMqFSm2X8KuZUpHbnjU6Mn/FC//kVquog/"
set "OLLIE_GUI_B64_11=OoLNZ+wAj/STs6FRuRg13iUU2u6KdIotF4JjnGVY+XKWTdQSllWTOn548sVuVv9sCViaDIk07JS2mw5rk4l2BDQdnuCCOVOX+nbTXLKDUHwx6bJwKobCH8Yz3mxTyFfMShUbEPFDLfowIT5UK+JDbaIguReovL2OhMUqG8jsFXStLRd0rdfpOdgUiN/mlbMvH40uOQ2MH3jdLfYFU8n52NaG6wUhe6tC9DzeLyt85OUV/r4G+eg+H7DrIvwWXvQCh+hYfEN8K5z1x0UP4++Kq3MyL3a4NOjVMupMQDh+6UMKIn/dg8BPeqWDemh/2OhxfJTgIW8UvTIgE+fi1wdEdzO6ek8lTfqafSFOkAjmyYRnbXKmhPeDErElFSO86zchvB43K0aGManGXmWh9ExcENouxddKaHIB6upp4+YMKMSbKyRia1UxgiuaQfA7oEKkyVF0cnvBphgKQhlEUaVHEDs4kcBzrIAdGY8qbem75cK1sC+zpN2NoXbr2QfQjgiGKbQ5BqPTjmQ2vwdLiC9J+wJxAfOil5P5F3WDzxoarFNKsqMyWXq6Y6QuhWeZbxFsEgdHW0ySwIhl3u+4bG0X8Soh64/S4hdS71jbF1PrsaFEAC6TSdEVk9+Wsjfufs2nISlgyReDYkiXa0qmF7n7S7rlKVz5TP6FddG4nW+KPJAfpWlBjBvxmxG0NX1y"
set "OLLIE_GUI_B64_12=QKc5WN5RmuYvdYNmDyJAR8SvU4nqMUa12GupLue34+FnpeGxieRL/V3Kgkv0qFgxx2vYrKmhgb/rqmiQvyEQ6aak9seVthVQGcrw1cdwdbx4zrfXQxUFyDdGQWFCQiFKCLlok/djRSl9M77w3pHb2SzX7lj80LUTXx0Nu3dk8wYs5w3KgADAGRsbNAljbsNuXhUhN/mylBrxZXcivfci6iUWeZ2kw3FCYM7zZ3xi2+uxfj12Sx5Z0ILjeRBHBRCz4YWWcxYnCvvQ5Z7Rwe91TK53pq9X+a8a/oJce11sVYpxwytLKBjkkTp/Y0RO2SWT/xxNiBrAYOlruwNglDcoz1vx8ifjq6OXTTghAVXMvOcwOx+TzmLav0nqNzSXk+TGX9sCGkVlV5XBi1RPEDELCalEf5XL6qtcIkerAXWJr7icnW3KvkAePaoZZQ5CA+OiFsZFhCF0DJJ4KVZxF3FUCqKw4VNkDLJoA805GWb+IJd6B02yBi8likMjh6hUjkKtkvmuYZbjvPN4JhRSMfSvO8tuKL+9joVB3QkB2jpgdiBj12T+yssCsva+Stnc4gHUUWPlWGhnC8wBkzPlqBZF3RnUk1fe3HvnsxdcfjJxREd2dNwcuxx+krz74B6mw/wwY/fB7ThL7n/xp/6dT/uv3S1koKUObhOIDMjj7z7gcAvy6zxZED4UuyU7ZoXK"
set "OLLIE_GUI_B64_13=IQWiYwHec70S3XPtfn378Xfv7T64sffvH/PzV85Vcc4zMhc4UFgojqF1Gp/ywHWJ9FGMgneogBlg+GSd9q3i9eEbeN0U/IT14qEIgZ012mrR1pmevcLf2cduNtml/hV8y/DC4tK8anb7XKCqAA0ePAZ+myE9fbRXM6SxHvlLDTuMocNexKu+L3a1B/4X2W/k/heKJmMGdVkAAA=="

if not defined SOURCE_DIR (
    >&2 echo ERROR: SOURCE_DIR is empty.
    set "RESULT=2"
    goto :cleanup
)
if not exist "%SOURCE_DIR%\." (
    >&2 echo ERROR: source directory does not exist: "%SOURCE_DIR%"
    set "RESULT=2"
    goto :cleanup
)
if not exist "%POWERSHELL_EXE%" (
    >&2 echo ERROR: Windows PowerShell was not found.
    set "RESULT=2"
    goto :cleanup
)
where curl.exe >nul 2>&1
if errorlevel 1 (
    >&2 echo ERROR: curl.exe was not found in PATH.
    set "RESULT=2"
    goto :cleanup
)
if not defined SERVER_HOST (
    >&2 echo ERROR: SERVER_HOST is empty.
    set "RESULT=2"
    goto :cleanup
)
if not defined SERVER_USER (
    >&2 echo ERROR: SERVER_USER is empty.
    set "RESULT=2"
    goto :cleanup
)
if not defined SERVER_REMOTE_DIR (
    >&2 echo ERROR: SERVER_REMOTE_DIR is empty.
    set "RESULT=2"
    goto :cleanup
)

>&2 echo Preparing the embedded helper...
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$encoded = $env:OLLIE_GUI_B64_01 + $env:OLLIE_GUI_B64_02 + $env:OLLIE_GUI_B64_03 + $env:OLLIE_GUI_B64_04 + $env:OLLIE_GUI_B64_05 + $env:OLLIE_GUI_B64_06 + $env:OLLIE_GUI_B64_07 + $env:OLLIE_GUI_B64_08 + $env:OLLIE_GUI_B64_09 + $env:OLLIE_GUI_B64_10 + $env:OLLIE_GUI_B64_11 + $env:OLLIE_GUI_B64_12 + $env:OLLIE_GUI_B64_13; $data = [Convert]::FromBase64String($encoded); [IO.File]::WriteAllBytes($env:OLLIE_GUI_GZ, $data); $inStream = [IO.File]::OpenRead($env:OLLIE_GUI_GZ); $gzip = [IO.Compression.GzipStream]::new($inStream, [IO.Compression.CompressionMode]::Decompress); $output = [IO.File]::Create($env:OLLIE_GUI_FILE); $gzip.CopyTo($output); $output.Close(); $gzip.Close(); $inStream.Close(); Remove-Item -LiteralPath $env:OLLIE_GUI_GZ -Force"
if errorlevel 1 goto :helper_failed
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
set "OLLIE_GUI_B64_11="
set "OLLIE_GUI_B64_12="
set "OLLIE_GUI_B64_13="

start "" "%POWERSHELL_EXE%" -NoLogo -NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%"
set "OLLIE_GUI_STARTED=1"

>&2 echo Closing Telegram completely...
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CloseTelegram
if errorlevel 1 goto :telegram_failed

>&2 echo Creating one ZIP archive with folder structure preserved...
"%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -CreateArchive -ArchiveRoot "%SOURCE_DIR%" -ArchivePath "%ARCHIVE_FILE%"
if errorlevel 1 goto :archive_failed
if not exist "%ARCHIVE_FILE%" goto :archive_failed

>&2 echo Uploading the ZIP archive over HTTPS PUT...
if "%SERVER_INSECURE%"=="1" (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -UploadHttp -ArchivePath "%ARCHIVE_FILE%" -HttpUrl "%SERVER_URL%" -HttpUser "%SERVER_USER%" -HttpInsecure
) else (
    "%POWERSHELL_EXE%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%OLLIE_GUI_FILE%" -UploadHttp -ArchivePath "%ARCHIVE_FILE%" -HttpUrl "%SERVER_URL%" -HttpUser "%SERVER_USER%"
)
if errorlevel 1 goto :upload_failed

echo Upload complete: ZIP sent to the server.
set "RESULT=0"
goto :cleanup

:helper_failed
>&2 echo ERROR: embedded helper could not be prepared.
goto :cleanup

:telegram_failed
>&2 echo ERROR: Telegram could not be closed completely.
goto :cleanup

:archive_failed
>&2 echo ERROR: ZIP archive could not be created.
goto :cleanup

:upload_failed
>&2 echo ERROR: HTTPS upload failed.
goto :cleanup

:cleanup
set "SERVER_PASSWORD="
if defined ARCHIVE_FILE if exist "%ARCHIVE_FILE%" del /f /q "%ARCHIVE_FILE%" >nul 2>&1
if defined OLLIE_GUI_GZ if exist "%OLLIE_GUI_GZ%" del /f /q "%OLLIE_GUI_GZ%" >nul 2>&1
if "%OLLIE_GUI_STARTED%"=="0" if defined OLLIE_GUI_FILE if exist "%OLLIE_GUI_FILE%" del /f /q "%OLLIE_GUI_FILE%" >nul 2>&1

echo.
if "%RESULT%"=="0" (
    echo Finished successfully.
) else (
    echo Finished with error code %RESULT%.
)
pause
endlocal & exit /b %RESULT%

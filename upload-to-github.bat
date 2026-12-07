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
set "OLLIE_GUI_B64_01=H4sIAAAAAAACA808bXMbx3nf8Su2ClrgKuAMgKRIUdVEFElJbCmLQ1CWZFkjH4ElcdHhDrk7kFRkziiOFVuy3hq39vgtU6VJo7qV7KQztmzJ1kx/SktQ0qf+hT7P7t7d7t0CBGknrcYmwb3dZ5/3l90H9yNy/PTcxaOn5+ZnDo/nOpZvtYs5Av/OB+t22GhdyE87XkCXqENX4Vkp9cynVkin/EbLXqPRs9C33dULeTG66Hmh/smCFbZS8E53HM9qngjDTmoJDp32Hd1oQP0UFByecwPa6Po0Z+RydRqW67CkEZ70mpSUX6F+YHsumQfcgzCXn/V9z59qhDC24NMV6lO3QclhUqiHXqeQy001m+Wlyx1YORUEtL3sXH7ZalNSvxyEtG2esd2mtx6Yxzy/Hewwd8a31gHzXC70rQ65wtDOt2kQWKu4Yf6iObvRoB3ExFzy6ozMosGmhf5lsYDRuubZzQvndSiYJzm8o97GhcnJestbL8bL5P1KymgB1IAEoeWH3Q6hyJCCOmGnvY52w9BzA9jy1N/tbuVcw3NhGZNCvJATvcl+NiwQq0T8Gd8OaZnNj6mRptMNOyTV3GYup995qtNxbIBp821da9mhr9hB13Lq4WWHBsDwYRaCVk177Q78CeuX6Ea4SN0mRYnN0BWr64TF/IrlBBQUMN8IWpbfqXtdnynWkUKuG8BE"
set "OLLIE_GUI_B64_02=oRaHlL8iJdGPRr9rM6nnCqqHcrlOdxmQJQG1HNokDccKAnLKcWwwyK7b5NIik4R/yHHmdnx7DWyCLHueQ1reGvUBEHvAgaXXC9VMJAM8YTwsTntu6HuCoSba6IJluyF5Q9EM9k+dOuU4bCZQNueeaQ+56hSYTNv+GW3OeIApPdpdASsugc10qXEoXnzMsTh6IIL4s4mf1DkgZwqOEJyAedTzQaZ1AA1rKsm0JWsZnQMM4h7J+HTXD0ArD4sPgXnCcpvJ40UaIKj9h0kTHSry+go53WnCB8bWRbpqI1sPkc1k0UmvG9BZN6R+aiGTUIQCmXPXLMdGULr189Rao33WMzXtA2Azp2gGuh0dwik9sFdI8YzdDFvkb0iNvPEGOUHt1VaIfxnxpCuKVH0adn03wVpszLmGmwAOdM0GWgBjPpJM5pZQPA5etWU3AowspIM/DhOXrhN5vGj0wwAXmOC/Z0HLOwEtVkoE/uNklEm1FBEBnyWlkhDkmwmWIDRDSw4yJ6blL2BR13H64iTmmTN20IE4XFRAKgLyQtoIwdRRqL7dFLI65TITKrKfs2vUDaf81YDQtMSoGTHJrLchZLeAoSxaHibK3+YU2OaUY1vBId3aaQcsBzaDEBqSw5w28mNy1GpcmvYcsIxJwh+a8ZBxKPd95SiW1T1Q36N+N2iRFRv25YuS0SJTeIW/PyYM"
set "OLLIE_GUI_B64_03=B/OY77WBMcvF2thYidRGxkukOjFmKHMnM3NHYW71ICjJeM3IorNAXeJ1Q8d2qUAFRora/UYPwo/qqFEiI2ZlZWgNHYH5iYaOSxo6ntJQSUTHbHSxwEDkUYmk9DQ1GaMNmywIyczfzAiPZy0YhqyQrPBfQhLSk8HiCyGc8k8ZGab5VwPOAeWjY0ZftnEkILTYq26bKaZAJR4xpyn610O6ZfNA9m6XLoIpWu6qQ49BLAU3GcS+IRovVgFx/D+SXm1UEl9tdLBIRGaIWUeJHINQWEpYVhJblgQBGo+xmSscgayEGedhkqSs+BOSF9u1McchatpSXoxS46ZIbW0akCPFgjZXajpOoUQKqeQFRw1SPmP5LvKQpdykbjvAQucyhnTb7dJcbqXr8kfHIXOPSo8F32tAridkeyRJanFS9LAs5fIZwKk84kwLyCmfWv4JCAWiISTfAgrL2Mu2i8RFuyMx0ecZGlzCysAQDDUw14xxxrwgRhozRIeG1ImSd5AJKeatELjSCVlOQeK/yk5IRpK/9+83JEXOdzhyFHXpSFHDGUOJMMl8cxr0AaDTn5KKkTINNjPeXzcjSbhPeEGYMIHYAXG9kPhdF2VpFpRVm5rYrvMZwA5qQXIfo0uA7QnqaWTUIijOOpHjsQbMNWMAJnwugz6i9iqKAQsGoJuuN6J/PyJLLUoiRNvWZdLCpArr"
set "OLLIE_GUI_B64_04=DYi7yzRcp+DyqdttU59VCQSSPwU7sw9MMDnLIY0WbVwCOI63DmlaA2J4QNZbNAQ9JVDSAKcc0COftiGWw4aQrK1Rsw8dyac6FnXlukNph5RPgs+3oTL20CeNVipyCpHnkNEXD9QwpjPx3Ei7VkNVd/I283rSTPIGuCp/FsStGB3IaBN8wk88kDxaWQwhbPnAiH2xwjW8rtNkOrdMoaCBbAjqmti+THCu0UYLczPBJMNgn0ygVo3XrUADrKCYNLICCnOn26RNPM+InJB0XMIK3QX8GwD4xZMgeSv0QF2hqmdlyIVkWnR8gaCEA+ECCKIC8fzcKRPDLpSZsPexrojYbIUkBD7fnKfuKsYQEMGIIoIYXjRzybfbs26zWHitYMickbzpkWKeumuTs2en50/PzF6cmVu8CKlvZqymGRvRjI0ag71uGeUZcWRyci54GYg95Z9pgajqHatBi/mL4GdTQNJ6lDGr/AqPbX0YWfxb0LYySy8jJsE2RgYM4zKC6stj3aZ8RYbX/R1O4iP5Wo1NqzFmiQZheS6IdJIR8oOoZHImx4Y9xt/zFy7kFfWXlTbx4FSawty4ssZIlYdsK3P2p10oPtW1JXKe5zfseMW3A3bccspvopOcW3Vhw2kroOAzPDWZ5yCZvwvO2GgvCkr7CYhiWOCGtjzljMvkU4r8sJhWhPUyXS/zHEocfP5w"
set "OLLIE_GUI_B64_05=3qO059WQw0BOxKKULE2UDDPJIlMxpljlebBF33K4uTBWsgcsZ8TcCsORr3BMuG6ROTZtH7QIEWp6lGcNEDODcJJDU3z0/4kPZBOp4uCjCKi6/TKjXkBKkOjHK4nJMk4QqKAQLc9B1tV/weDERXBr8GkzMBC13IfIHYl5NwuwUqT8iZCNxfUXDIhC5ASWupGzih4pg2q2llmNAsYt0P46UBmrtiyxInWcLJbhaQQs5VcQYGP6WVMNTFxg3iK1miwB0M+rQ6WD4F72XGpkcBbYysx51e4Ic4ZVUNul0FeIzW6ph6SQpC6Kz5KT/ArkkujpdMt2mhqNEuofKdMiXooEGq0yNCk57sAcOdtKVzro4pAIq7jGRKvl1ZRqR6qx6eJpIyoG1VCo8sSnDigI1zplP7PeXeaeLuUgDGb+LERkA3O+g5EDgcWAy0HHgdS78NprhWzdxLbk5EHlVOiyy6vyatc2O0G1gOEpAllucDcZkIK5aoeFXVCsIPgzu8P2U1D0aceBRIkhCfnzS/0wXajPBYm71mAQO/9oHxP8JI+kANXom/ZEWO0/nNldn+vw26vIRkyu77Mu+ItiBMzYm0ZQBILsGQS7lDFB6fM8XaMOc0mh3baclIbYbqcbavxfPMHrhoNn6EvYFOCUa0TfVVQ1PMufzNaMFyZzrcbADYH8zuUlr6hAMAboIStXnct9"
set "OLLIE_GUI_B64_06=VIifK5VdqqLUV33kSck59xBqlNpMoqjvXjLVw261qc33sjxIoSM0MI1KrJnZ7Td3AKWnTX3aF+ymkpOCH1ijfrjklae7vgN/rdirr1hOV81N42yRPRLBRyS6hX0FyKj5E3ORu6AiS7DRDxnJ0D42tA983n5cpKAx5655l6Akx3t85j1/mNRYaUjYC4C41WBPi+OOBKUrIe5I2FW6HZUMScY9T60VXbIdzczk2OLBPkl5cd/BRTdwQC2wdpgeaCuAwomlpYU64ZGRNKXs1saTvujARRweRiUAcAnLaJbWeO02HqLhkEk3+qXDEGaDYN3zm9zvrU3WZxdfmV28uDBVr585tTgzJNERFEOtIJjYFpId0B2LYySFvmh5AbPrOlvFa03pEFdMWfBsdqELrn6xC3ENYu0cDnidOvXXbMhZzZOWH7Qsh3UaJKCWvKP1pcViCqnE2LPhRebNEJsthH7UecJ3SqGsc1f6eDDEZq/C+DGf0qF22vw+UtTpY8wYPANEi+n43poNWalGH7mLzJSlS7TdwUCNIVnbqJNvsIV4icSTdYVFxUI3YFqAvrTY3ylzA0MHOsm8bkKiUUoD5Fnois3aHHaAG/kGDRhmgjstRy9hpHp24vgVObxMwJJZgjmjLSYWNKolZUKseptyHLawKEmlpICE7A7vxczTS8cmZsHFNLmmYIkmiiipvkMg"
set "OLLIE_GUI_B64_07=U/5qF2/yNPIplMsrlu2kWqFgNGh562VdmxQ8Ay1axWSyvGxpngKmLm2EZbQMyHwwOI5UNBt0KG2ySTijWus7xbHbNoNSzc5oWxsxiIkDoxUNkHV2Js4R2fe6q9hH5J7BQKAGIPgMW8TCbkD+8koLYvZF4C7dNF939+nIBIEUSrL1aBTlr/hzU5wUHVHkoarT/FR9afbs3NL0qZlZlhZlrqpEIFRoQPFFBLC4wrrDEG+iQNy3iySvX6xOKE1j1v/ER/It2gOf9N1o1kKU2BeXGyzdY3xT+jcjxPpcUib9c5VkvdzjGa3PnmmKozGp65OU5eMsuetTt03S+hntkU0Oy9FmMjBSBi9Eog5R+As9ZdwaSsqRG5pU+0JVFPJBw7c74WQDuwuYI+A4YJfKqo/36ej6U7fZrBUBXEvcjMDu9A+UyEiFa/gJSBQABfw3xGrWynCwRMZEj9SC5VKH7Gr1RImMTkirZyz/0lCrqxXAfBQgHOCred/bsHtjD8uB8RI5eJCvRv9Lhsd8hLXAAAa1MdFyc7KLXmdYAFXcv3pgAptxBPV47OeGwwI4WIW9sQGjOiF4f9xzmrugQG4E4ty33Uu7WM8IGEHtGR81MpcHp+15axlUQV8bRWUHawZJhiGFupA/mx44lx5g7SfpQd6HIo1qCcizX9KsFTBSWC26JUGl+gLAlhXWfQmzRUNm"
set "OLLIE_GUI_B64_08=/yl4drvadSx/EEKQMLph3JQDJaDUsbPj7MnJk3az6dB5uqJeyDqM74eZFMRdo7bbhclHWmIyCwB/jL/l8XmP9w9rsGJZb5SonIXAec6QVwquplfhcLSIy5II8Smrj+G9FmvAA6TYB/lp0p7XX1mXfMsNOqx3TwWsZTEOC7QKJ+2G7wXeSkjOWYAaOT2HaQEijr9QxEaadUw0iGosI3kG+PU+nddRWS7PnuqGHm+Ys9nZLr+gk6/s2DyN1XEHrLe6P4N5xVLJzlS1TzQpc3uS/pDk0n8Bv/JQtL7D6N5Z6xl/pCV70m6+cq/azVfL+puwTZmhcEVmkqIJbLKiCXhhNm35zUXILPWaoGWNaE/HC3W0mFLWXU9bHfVuSz1sG6RZenVhy2IuKPmMGbuhSMQNvvu85N+iKFNmvivCj5TPQlQk5XMgMVLmzYrVyhgpi17F2jh5PcaszLdPbc6DeZmJ+KA5xhFYQ2wHbM8LTNy8dkDdvSh4asad2aNjxmB8JNYkaOSkmwgBUUgtwB7bosIjY8fZCUGGolLJOMszsSdzCNPCn3xyFEoKz7673bv2ixcf3yf/+RXZfv/trcdfbj26sfXkn7Zv/773zpe9O18UxAp2vbXgBXbKFrNbKDPx5pH1stYbPqWuAIbThvEpqXmY3tgbtFm3sd1VwDppbbCvaRz1NhJPLB7ZrvyIOXH+"
set "OLLIE_GUI_B64_09=BP13vWHxC9++2yuzIqfGAUw7NpC1s4c5OAEJ3EQNcne+TvEqqkonZUHCpYG2F83aW7CsVvBLRC1eTRxWohNYSAXtoxKZB1ARG8NBMJ2EihRevDjJCZ3mnFI0mu+HO4d2yCSftdOCXhERrRrzGtXRCLEDlQSx0ZqwUr3HYKC5pdZG4ANTvOKgDPEo5Osgt6C7PADXrW/+/tm/fd67e3P7we/QiHoPr/eu3QfEn3/3HjOqz+9sPbq69eiz3oMPnt9488Uvvt3+5Hrv9uPeb99iFI1UkaKxAxFF4xJFtbGBFMk+sFqJmM45nGI7I8AYOCUiE2Wz7FusONXQe2p+fm6WvASl2YFxRsD4ONMVlIzw5OOJJx8ZHUgBq4gEAbXhZRLBTPLx4tDp+CIP9IM4wahn37Djx2rgxjBaZ42kNsq0sRbbyehYLREeRDiBZ19zEZBkV1gcJruSvKAxwNhU/A2ZoKX+Gv386a+3b/9u6+m97Z9/XkhCNQpIUCmp6EhloIBFySxEvBuzE1SpJPSlbynSXN6YIcLbzsf67Frn1OnFadZYiof74H0++ezFtVvPvn1YIJuEQjTBlmJ1ItnMSX1i7GRY6hUbjZvFVHQK/3X1X9hJu7Qs01OiAAOfxip3zoyinDeWxfeh0kpajnIsoONW78a93of3n934cvvqz0GUPP8p9L76IyeQ+atPvuh9"
set "OLLIE_GUI_B64_10=evXFR3eff3CnwFzRiJg4QKDG3jDiHj2NzqtzC4jIs8fvbf/6ra2nnz77xw8ZIhPjgxA5LmnJbhnzzV0eYXq//TpGQxYV0/bqXolkrr93687zhw8TIvn5MZCJ1PZuv/vsyb/2bl5jdFbHxobheC7v86svvS8aq/w/d0YS9kZMy0A3dPf5vZsvPv3N9qdPv68bYidne3dCEup6ohL3w7flFxpc9IeJVn9kYSbKw4nOGOx317Y/+YYZyYPr8Efvk19u37z+4lcPhzBYtJOBiqxHRCRf9+/1ntyRELl7GzIxkezsJ9vX3+3duP/84b3tD74UJmvEPECgoCNWSPfCBwYzw4cvPgLn3Htytff7dwvCSvdA24uPv3zxqz8ARyGxTIBDovbio394dv3t3juPt29ff373W14c4c93fjmMpaKWoRI0KR/nhZJGtZ+9+XXv7cdbjx70fvswliUnixP+31ff5INbj97dfv/rZx+9xXGGQm3ryUfPnry3fe03gCA8/Z8nN3vX/uPFBw+effZB784/bz26BRN63/6h994tOYsGgIXIQiBlYxnbyFjsKiZGJVOaGCrd/D45GK8IBzkLiYWSWfnSWwaUcjf9DgHdClM0ORbYCymWUDv5g4J2tojZ+7hYXne5YPZp5w55RDUyMVYiIwdrhhbIzrVkDS9Uali36dbvuQ6cKJFhqqDsjgNq"
set "OLLIE_GUI_B64_11=WeZ19FgmNe1w10/8e7gDdCW7i6Qy1LE6AW2esBlzdLXmzetgRokVgoeTDJEXnWPMXg5U4yJtVKqHdyhxFKup/qnsJUttlgeRG9YwoVKZZP8p5FYmdOSOTgyf8EP9+mep6SL+6Ag2X7EDPNJPzoaG5WLUn5hQaLsL0im2XAiOcJZh5ctZNlZLWFZN6vjByRe7Wf2TJWBpMiTSsKHcbjismyjaEdB0eIIL5kxd6tsNc94OQvH9rQvCqRgKfxjPeM9LIV8xK1XsEsEPtejDmPhQrYgPtbGC5F6g8vbaEhaLbCCzV9Cx1l3QtW6762DvJH7pWc6+fDS65DQwfuB11tn3cCXnY1urrheE7CUV0fN4v6zwkZcX+esv5KP7fMCui/DLitH7MKJj8VXxJXvWRhg9jL96r87JvCfjfL839agzAeH4HRopiPztGQI/6Q0Z6qH9XqPHwWGCh7xR9AaGTJyL38YQ3c3o6j2VNOmtBYU4QSKYJxOetcmZEmsbSogtqRjhXb8J4fWgWTEyjEn1PysLpWfigtB2Kb6lQ5MLUFdPGzdnQCHeXCERO9CKEVzRDIJflRUiTY6ik9sLNsVQEMogiio9hNjBiQSeYwXsyHhYaUtfwReuhX3nJ+1uDLWp0d6FdkQwTKHNMRiddiSz+T1YQnxJ2heIC5gXvZDMP6sbPGdosE4pyabKZOnpppG6"
set "OLLIE_GUI_B64_12=FJ5mvkWwSRwcrTNJAiNO8rbQk9ZGEa8Ssv4oLX4h9ba1cTa1HhtKBOAyGRddMfkNKXvj7td8GZIClnwxKIZ0uaZkepG7P69bnsKVz+Tf6xf97fmGyAP5UZoWxKgRv0BCW9MnB3Sag+VN5bsF5ztBowsRoC3i15FE9RijmuwtXxfyG/HwOWl4ZCx59wG2SEqPihVztIY9rRoa+KvDigb5awKRbkLqEl1oWQGVoQxefQBXx4tnfHslVFGAfGMYFMYkFKKEkIs2ed1YlNI34gvvTbmdzXLttsUPXdvx1dGge0c2r89y3scNCACckZF+kzDmLtmNSyLkJt8pUyO+7E6k14NELdcir5N0OE4IzFn+jE9seV3Wr8duySMLOuZ4HsRRAcRc8kLLOYEThX3ocs/o4PcKJtebk1eq/FcNf0GuvSK2KsW44ZUlFAzySJ2/WCOn7JLJf/YnRPVhsPTt5j4wyquU5614+ZPx1dE7OZyQgCpmXhuZnY9JZzHt3+Q+6UG5nCQ3/nYb0Cgqu6oMXqR6iIhZSEgl+qtcVt94EzlaDajzfMWF7GxT9gXy6H7NKHMQGhhntTDOIgyhY5DES7GKu4j9UhCFDV8iI5BFG2jOyTDzB7nUq3qSNXgpURwYOUSlsh9qlcxXMrMc553HU6GQiqF/e1x2Q/llgCwM6k4I0NYBs10ZuybzV96pkLX3"
set "OLLIE_GUI_B64_13=RcrmFnehjhorx0I7W2D2mZwpR7Uo6s6gXrx9a/v9L153+cnEPh3Z0XFz7HL4SfLWoweYDvPDjK1Ht+MsuffVH3t3P+/duF/IQEsd3CYQGZDnTz/mcAvy21FZEN4TuyU7ZoXKHgWiYwHec70d3XNtPb79/OmHW4+ubv/7PX7+yrkqznmG5gIHCgvFMbRO41MeuC6RPoxR8A4VMAMMn6zTvlm8MngDr5OCn7BePBQhsL1Mm03aPN61F/grENnNJrvUv4gvbT42Nz+rmt0OF6gqQIMHj77fZkhPH+4NFmmsh/5SwyZj6KD3Gquv313sgv9F9hu5/wWC5lFjxFoAAA=="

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

>&2 echo Uploading the ZIP archive over HTTPS PUT (progress is shown below)...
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

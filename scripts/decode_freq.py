#!/usr/bin/env python3
"""解码浏览器抓取的 f.req 参数"""

import urllib.parse
import json

encoded = '''f.req=%5Bnull%2C%22%5B%5B%5C%22%E6%8F%8F%E8%BF%B0%E4%B8%8B%E8%BF%99%E4%B8%AA%E5%9B%BE%E7%89%87%5C%22%2C0%2Cnull%2C%5B%5B%5B%5C%22%2Fcontrib_service%2Fttl_1d%2Fzowvqwm7opc44fiypn62len72xef231766733331_AfrohUWw9nPREjjQWPJZw-Oz0yvW_tomRpQaJ1XNs_4NLe0qdSIniIg_62q_%5C%22%2C1%2Cnull%2C%5C%22image%2Fjpeg%5C%22%5D%2C%5C%22generated_image_2e10409c-fd65-4832-a621-75b21ea6a2ac.jpg%5C%22%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2C%5B0%5D%5D%5D%2Cnull%2Cnull%2C0%5D%2C%5B%5C%22zh-CN%5C%22%5D%2C%5B%5C%22c_7d755c5257c04e9e%5C%22%2C%5C%22r_c06ce578c8178800%5C%22%2C%5C%22rc_3a7cf0e1b2199663%5C%22%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2C%5C%22AwAAAAAAAAAQANM7mBjXKZT50CaYtRk%5C%22%5D%2C%5C%22!PD-lP2fNAAZT9fabc_VCDINSOWmT0p47ADQBEArZ1AXbFXg1Gw0oTm1IyDiEPQ5i1eAFO6aGsWH7IWIsbzGo6gPBbDHG951zo8gSAjR3AgAAAEFSAAAAAmgBB34AQXlET6T6lzUvfxszfsVGZhE4vsbaa2yLMgSjbKB8uCQ371AvV9NgNvasOb9DkXUZa0L_mYvEoPIqAQVggsAb2E50mQN-wv42SXxKWtfnoiagyLkQpRpOespKgZRcnXXq2AliSgCexgXhAkcy_8FJP0izdoc_-ZAHEPbVXVTOI8v_Z_OkQ83UwvHtFyMsC6TERGaXibPgT355vyNicAnfDLOwmTdsb5ETRzgv2uEFoK83FXacQCe4XyW0dBC-CUC1LaN_Mtg232l-cINagwdMnXv6paYXMPpUjVFxrihOHstJiOpcHbTiamNJlT2_qhlhZIRFXuMm53vaHS0_N2lrTuQFLOTLh6eSRKqSoSEgqU9TepLXBj-c38Ywk1RS9Qx3vTz4fJxfh7fcdpS-rO94NnEwEEUssndWH2-293hAYCsA4zkRFzmAgeHtAtjQPWuWusagaaED4urXo2iJ9Q4DinGwthvxcJvdMHKd7D9K16BXHPxzWcaKs5QDpwTwOZ5bTV_ZAkTOz_10uvYx-q_VYzafTWOz2l1l6tnwD8FBwlZwbquXjqWA6PpZOUPOGUhgsVAFuPG9ZYjyb2DkvtWyjkmSXE5Bss4P3OnJ0ViIOJf0sEGZO_7xGP7AEgz4bZzqaBqIkCgHB97Xeri0Mm3cO4rkty2nc--TRrLcxOB2smy0SAC1xbYoUXmlgjEnP4RF6MIlgbIpshjtxxdcLkD6dm3_G3pQKXOS2Pj-ByFd1uDiXejWq5l1Rv5khQ8hS-oILy_eT7q3tC9-dcP4PqvsWuMpJcVAV-QF3bPBC_RrefLDt_057-a93CxWsGmyxnCL0v1BWanWjSr_RfVWyxAK5xyF38mOztvKxlWn065ywemg1PmCRrwybMvoZsLqtGxniupmxQG25opsTh62bPZ4uBrE-dUbk_UxVG_VNOw0Es2WJG_m9fEaHMFrIVIVuA1Y-Fxa2-KX9v3h_OXcUJaBABOZQrrEHZyO0gOcHPhZjhrLIRB5RwMbPELUsguWbTyY8Dq-WOzMBwgm_opr6OPgj79kjaqNgRbZNX-ftoHB01KTloa4AM_h4nY8YZPXLuPj3WVx3oFiNstp4k1N_v5YH94fxQE7LMGkttY5Vsw3mT4MW5cwcFVu-jOXJsCzdlT7IRn0BkcY_xL2hyjWCZocq4JRbeSr5vr3EdmpAvFeSZnNJjt2kjI1gcH030BbqQSgMCj8htMxB1OEpUEe9rRKb3f1cJWpaOE8HEfyo9JE0IOFaB2b7rVznLADGKUtY876d7FH%5C%22%2C%5C%22ba7f762cef14127f070843cc93867f51%5C%22%2Cnull%2C%5B0%5D%2C1%2Cnull%2Cnull%2C1%2C0%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2C%5B%5B7%5D%5D%2C0%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2C1%2Cnull%2Cnull%2C%5B4%5D%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2C%5B1%5D%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2C0%2Cnull%2Cnull%2Cnull%2Cnull%2Cnull%2C%5C%220F6313A0-A6ED-4A49-9010-8F8C34FA3CD3%5C%22%2Cnull%2C%5B%5D%2Cnull%2Cnull%2Cnull%2Cnull%2C%5B1766733277%2C197000000%5D%5D%22%5D'''

# 解码
decoded = urllib.parse.unquote(encoded)
# 去掉 f.req= 前缀
decoded = decoded.replace('f.req=', '')
print('解码后的 f.req:')
print(decoded[:500] + '...')
print()

# 解析 JSON
outer = json.loads(decoded)
inner = json.loads(outer[1])

print('=' * 60)
print('inner[0] (消息+图片):')
print(json.dumps(inner[0], ensure_ascii=False, indent=2))
print()

print('=' * 60)
print('inner[2] (会话上下文):')
print(json.dumps(inner[2], ensure_ascii=False, indent=2))
print()

print('=' * 60)
print('inner[3] (SNlM0E):')
snlm0e = inner[3]
print(snlm0e[:80] + '...' if len(snlm0e) > 80 else snlm0e)
print()

print('=' * 60)
print('inner[4] (未知字段):')
print(inner[4])
print()

print('=' * 60)
print('inner[5] (未知字段):')
print(inner[5])
print()

print('=' * 60)
print('inner[6] (未知字段):')
print(inner[6])
print()

print('=' * 60)
print('inner[7] (未知字段):')
print(inner[7])
print()

print('=' * 60)
print('inner[17] (模型选择):')
print(inner[17])
print()

print('=' * 60)
print('完整 inner 数组长度:', len(inner))
print()

# 打印所有非 null 的字段
print('=' * 60)
print('所有非 null 字段:')
for i, val in enumerate(inner):
    if val is not None:
        print(f'  inner[{i}]: {json.dumps(val, ensure_ascii=False)[:100]}')

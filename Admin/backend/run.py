import os

import uvicorn

if __name__ == "__main__":
    # Render/host cap cong qua bien PORT; reload chi bat khi chay local (DEV=1)
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=os.getenv("DEV", "") == "1",
        proxy_headers=True,
        # Chi tin header X-Forwarded-For tu proxy nay. Mac dinh chi localhost -> chay truc tiep ra internet
        # khong bi gia IP de lach rate limit. Tren Render dat FORWARDED_ALLOW_IPS="*" (xem render.yaml).
        forwarded_allow_ips=os.getenv("FORWARDED_ALLOW_IPS", "127.0.0.1"),
    )

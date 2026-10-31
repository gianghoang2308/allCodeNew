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
        forwarded_allow_ips="*",
    )

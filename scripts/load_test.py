"""Authenticated, bounded load check. Run against a disposable workspace."""
import asyncio, json, os, statistics, time
import httpx
async def main():
    url=os.environ['SENTINEL_URL'].rstrip('/')
    key=os.environ['SENTINEL_API_KEY'];wid=os.environ['WORKSPACE_ID']
    results=[]
    async with httpx.AsyncClient(base_url=url,headers={'Authorization':'Bearer '+key},timeout=120) as client:
        gate=asyncio.Semaphore(4)
        async def request():
            async with gate:
                start=time.monotonic()
                r=await client.post(f'/api/w/{wid}/ask',json={'question':'What security policy is documented?'})
                results.append((r.status_code,time.monotonic()-start))
        await asyncio.gather(*(request() for _ in range(12)))
    elapsed=sorted(t for _,t in results)
    print(json.dumps({'requests':len(results),'http_status_counts':{str(c):sum(code==c for code,_ in results) for c,_ in results},'median_seconds':statistics.median(elapsed),'max_seconds':max(elapsed),'note':'429 is expected under per-workspace serialization. HTTP 200 streams must also be checked for application error events.'},indent=2))
asyncio.run(main())

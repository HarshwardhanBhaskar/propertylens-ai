const {spawn}=require('node:child_process'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert');
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'lens-'));
const server=spawn('python',['app.py'],{windowsHide:true,env:{...process.env,...(process.env.LIVE_SMOKE?{}:{OPENROUTER_API_KEY:'',APISH_KEY:''}),PORT:'18765',NO_BROWSER:'1'}});
const chrome=spawn('C:/Program Files/Google/Chrome/Application/chrome.exe',['--headless=new','--no-first-run','--disable-background-networking','--remote-debugging-port=0','--user-data-dir='+tmp,'about:blank'],{windowsHide:true});
let socket;
const pause=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const file=path.join(tmp,'DevToolsActivePort');
 for(let i=0;i<60&&!fs.existsSync(file);i++)await pause(200);
 const port=parseInt(fs.readFileSync(file,'utf8'));
 const pages=await (await fetch('http://127.0.0.1:'+port+'/json')).json();
 socket=new WebSocket(pages.find(x=>x.type==='page').webSocketDebuggerUrl);
 await new Promise(r=>socket.onopen=r);
 let id=0;
 function call(method,params={}){return new Promise(resolve=>{socket.onmessage=e=>{const x=JSON.parse(e.data);if(x.id===id)resolve(x.result)};socket.send(JSON.stringify({id:++id,method,params}))})}
 async function run(expression){const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception.description);return r.result.value}
 await call('Page.navigate',{url:'http://127.0.0.1:18765'});
 await pause(700);
 for(const width of [375,768,1280]){
   await call('Emulation.setDeviceMetricsOverride',{width,height:820,deviceScaleFactor:1,mobile:false});
   assert(await run("(()=>{const b=$('send');return b.scrollHeight<=b.clientHeight && b.scrollWidth<=b.clientWidth && b.getBoundingClientRect().right<=innerWidth})()"), 'Ask assistant clipped at '+width);
 }
 if(process.env.LIVE_SMOKE){
   const result=await run("$('pages').value='1';$('question').value=document.querySelector('.example').textContent;ask().then(()=>[document.querySelectorAll('tbody tr').length,document.querySelectorAll('article img').length,$('chat').innerText.includes('LLM planner'),$('chat').innerText.includes('% savings'),document.querySelectorAll('tbody a[href*=spid]').length])");
   console.log(await run("document.querySelector('.summary').textContent"));
   console.log('Live rows, images, LLM, pair, links',result);assert.deepEqual(result,[2,2,true,true,2]);return
 }
 assert.equal(await run("$('mode').value='snapshot';$('question').value='Compare the top five in Mumbai';ask().then(()=>document.querySelectorAll('tbody tr').length)"),2);
 assert(await run("document.querySelectorAll('.sort')[1].click();document.querySelectorAll('.sort')[1].click();document.querySelector('tbody').innerText.includes('Lowest rate') && document.querySelector('tbody a').textContent.includes('West')"));
 assert(await run("document.querySelectorAll('tbody input').forEach(x=>x.click());document.querySelector('button:not([disabled])')!==null"));
 assert(await run("[...document.querySelectorAll('button')].find(x=>x.textContent.includes('2/2')).click();new Promise(resolve=>setTimeout(()=>resolve($('chat').innerText.includes('First minus second')),500))"));
 assert(await run("document.querySelector('.pick').click();ask().then(()=>$('chat').innerText.includes('0 listings have more space'))"));
 await call('Emulation.setDeviceMetricsOverride',{width:375,height:820,deviceScaleFactor:1,mobile:true});
 assert(await run("document.documentElement.scrollWidth<=375"));
 assert(await run("$('reset').click();previous===null&&!document.querySelector('table')"));
 console.log('Chrome OK: chat, sort, highlight, benchmark follow-up, mobile width, reset')
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>{socket?.close();chrome.kill();server.kill()})

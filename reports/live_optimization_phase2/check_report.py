"""Exercise the final offline artifact in Chrome without serving user records."""
import json,subprocess,tempfile,re,html
from pathlib import Path
from events import out
chrome=Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
exercise="""<script>
let checked=0;let issues=[];
for(const option of $('run').options){
 $('run').value=option.value;draw();
 if($('recordsTable').querySelectorAll("tr").length!==D.events[option.value].length+1)issues.push("missing rows");
 if(document.documentElement.scrollWidth>innerWidth+2)issues.push("overflow "+innerWidth+" "+document.documentElement.scrollWidth);
 if(D.series.some(x=>x.run===option.value)&&$('perf').querySelectorAll("svg").length!==4)issues.push("chart");
 if(D.models.length&&!$('model').querySelector('table'))issues.push("matrix");
 $('filter').value="ungraded";events();$('filter').value="";events();
 checked++
}
const pre=el("pre",JSON.stringify({checked,issues,width:innerWidth,charts:document.querySelectorAll('section').length}));pre.id="html-check";document.body.append(pre)
</script>"""
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    file=Path(tmp)/"audit.html"
    file.write_text((out/'index.html').read_text(encoding="utf8").replace('</body>',exercise+'</body>'),encoding="utf8")
    for width in (412,1366):
        proc=subprocess.run([str(chrome),"--headless=new","--disable-gpu","--disable-background-networking","--no-first-run",
          "--user-data-dir="+str(Path(tmp)/str(width)),"--window-size="+str(width)+",850","--virtual-time-budget=2000",
          "--dump-dom",file.as_uri()],timeout=45,capture_output=True,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
        result=re.search(r'<pre id="html-check">(.*?)</pre>',proc.stdout.decode("utf8"))
        assert result,proc.stderr[-400:]
        check=json.loads(html.unescape(result[1]))
        print(check)
        assert check["checked"]>=2 and not check["issues"]


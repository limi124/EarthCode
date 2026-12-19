import json,sys,threading,time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request,urlopen
sys.path.insert(0,str(Path('scripts').resolve()))
import workbench as w
from workbench_downloads import Downloads
from workbench_community import Community
with TemporaryDirectory() as temp:
    w.DATA=Path(temp).resolve(); (w.DATA/'threads').mkdir(); w.COMMUNITY=Community(w.DATA)
    w.DOWNLOADS=Downloads(w.DATA/'downloads',w.complete_download)
    server=w.ThreadingHTTPServer(('127.0.0.1',0),w.Workbench)
    server.community_only=False;server.community_origin='';server.public_origin=''
    base='http://127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    def call(path,data=None):
        req=Request(base+'/api/'+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
        with urlopen(req,timeout=15) as r:return json.load(r)
    def finish(id):
        deadline=time.monotonic()+50
        while time.monotonic()<deadline:
            t=call('downloads/'+id)
            if t['state'] in {'completed','failed','cancelled'}:return t
            time.sleep(.25)
        raise AssertionError('task did not finish')
    try:
        tid=call('threads',{})['id']
        catalog=call('admin/catalog');assert any(x['code']=='330106' for x in catalog)
        task=call('threads/'+tid+'/download',{'provider':'admin','code':'330106','set_study':True})['task']
        cancelled=call('downloads/'+task['id']+'/cancel',{});assert cancelled['state']=='cancelled'
        deadline=time.monotonic()+5
        while task['id'] in w.DOWNLOADS.processes and time.monotonic()<deadline:time.sleep(.05)
        call('downloads/'+task['id']+'/retry',{})
        result=finish(task['id']);assert result['state']=='completed',result
        state=call('state');thread=next(x for x in state['threads'] if x['id']==tid)
        assert len(thread['layers'])==1 and thread['study_area']['name']=='西湖区'
        assert call('threads/'+tid+'/study-geometry')['type'] in {'Polygon','MultiPolygon'}
        failed=call('threads/'+tid+'/download',{'provider':'admin','code':'000000'})['task']
        result=finish(failed['id']);assert result['state']=='failed' and result['error']
        print('PASS live HTTP: admin catalog, asynchronous submit, cancel, retry, boundary import, exact study geometry, failed-task error')
    finally:
        server.shutdown(); server.server_close(); w.DOWNLOADS.pool.shutdown(wait=True)

"""On-demand, user-granted single screenshots (no continuous capture).

The bridge only queues requests and returns JPEG content. A running local
platform helper captures a frame under an explicit, volatile grant.
"""
import base64
import hashlib
import json
import secrets
import time
import re

MIB=1024*1024
MAX_SCREEN_BYTES=10*MIB
DEFAULT_SCREEN_BYTES=5*MIB
MAX_SCREEN_MINUTES=1440
MAX_CAPTURES=6
SESSION_CAPTURES=60
MIN_INTERVAL=10
HELPER_TTL=8
REQUEST_TTL=30
SELECTION_TTL=120
BACKENDS={'wayland':{'region':True,'named_output':True,'scope':'all displays or named display'},
          'wayland-display':{'region':False,'named_output':True,'scope':'all displays or named display'},
          'windows':{'region':False,'named_output':False,'scope':'primary display'},
          'macos':{'region':False,'named_output':False,'scope':'primary display'},
          'x11':{'region':False,'named_output':False,'scope':'visible X11 desktop'}}


class ScreenAccess:
    def __init__(self,clock=None):
        self.clock=clock or time.monotonic
        self.grant=None
        self.job=None
        self.helper_until=0
        self.helper_backend=None
        self.helper_id=None
        self.consent_epoch=0

    def _expire(self):
        now=self.clock()
        if self.grant and (now>=self.grant['expires'] or now>=self.helper_until):
            self.revoke()
        elif self.job and now>=self.job['expires']:
            self.job=None

    def allow(self,principal,workspace,minutes,deadline,max_bytes=DEFAULT_SCREEN_BYTES,output=None,region=False,session=False):
        if not isinstance(principal,str) or not principal or not isinstance(workspace,str) or not workspace:
            raise ValueError('Paired client and workspace required')
        if minutes is not None and (type(minutes) is not int or not 1<=minutes<=MAX_SCREEN_MINUTES):
            raise ValueError('Choose 1–1440 minutes or no timer')
        if type(max_bytes) is not int or not MIB<=max_bytes<=MAX_SCREEN_BYTES: raise ValueError('Image limit must be 1–10 MiB')
        if output is not None and (not isinstance(output,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',output)): raise ValueError('Invalid display name')
        if type(region) is not bool or region and output is not None:
            raise ValueError('Choose a local region picker or a display, not both')
        if type(session) is not bool or session and (region or minutes is not None):
            raise ValueError('Session mode is for non-interactive display grants only')
        self._expire()
        if self.clock()>=self.helper_until:
            raise ValueError('Start a supported local screen helper first')
        caps=BACKENDS[self.helper_backend]
        if region and not caps['region'] or output is not None and not caps['named_output']:
            raise ValueError('This screen helper does not support the requested scope')
        self.grant={'id':secrets.token_hex(12),'principal':principal,'workspace_id':workspace,
                    'expires':min(deadline,float('inf') if minutes is None else self.clock()+minutes*60),'count':0,'limit':SESSION_CAPTURES if session else MAX_CAPTURES,'session':session,'last':None,'max_bytes':max_bytes,'output':output,'region':region,'backend':self.helper_backend,'helper_id':self.helper_id}
        self.job=None
        self.consent_epoch+=1

    def pairing_offer(self):
        """Snapshot exact active helper at authorization-page creation; never replace a grant."""
        self._expire()
        if self.grant or self.clock()>=self.helper_until or not self.helper_id:return None
        return {'helper_id':self.helper_id,'backend':self.helper_backend,
                'scope':BACKENDS[self.helper_backend]['scope'],'epoch':self.consent_epoch}

    def accept_pairing_offer(self,offer,principal,workspace,deadline):
        if not isinstance(offer,dict) or self.pairing_offer()!=offer:return False
        self.allow(principal,workspace,None,deadline,session=True)
        return True

    def revoke(self):
        self.grant=None;self.job=None;self.consent_epoch+=1

    def state(self,principal=None,local=False):
        self._expire()
        now=self.clock()
        result={'helper_available':now<self.helper_until,'grant':None,'job':None}
        if now<self.helper_until and self.helper_backend in BACKENDS:
            result['backend']=self.helper_backend
            result['capture_modes']=dict(BACKENDS[self.helper_backend])
        g=self.grant
        if g and (local or principal is not None and principal==g['principal']):
            result['grant']={'workspace_id':g['workspace_id'],'remaining_seconds':None if g['expires']==float('inf') else max(0,int(g['expires']-now)),
                             'max_bytes':g['max_bytes'],'output':g['output'],'region':g['region'],'backend':g['backend'],
                             'remaining_captures':g['limit']-g['count'],'session':g['session']}
            if self.job:
                result['job']={k:self.job[k] for k in ('id','status','reason')}
        return result

    def request(self,principal,workspace,reason):
        self._expire()
        now=self.clock();g=self.grant
        if not g or g['principal']!=principal or g['workspace_id']!=workspace:
            raise ValueError('No local screen grant for this workspace')
        if now>=self.helper_until: raise ValueError('Native screen helper is unavailable')
        if not isinstance(reason,str) or not 1<=len(reason.strip())<=300 or any(ord(c)<32 for c in reason):
            raise ValueError('Provide a short screenshot reason')
        if self.job and self.job['status'] in ('awaiting selection','queued','capturing'):
            raise ValueError('A screenshot is already pending; poll its ID')
        if g['count']>=g['limit']: raise ValueError('Screen grant capture limit reached')
        if g['last'] is not None and now-g['last']<MIN_INTERVAL: raise ValueError('Screen request rate limited')
        g['count']+=1;g['last']=now
        status='awaiting selection' if g['region'] else 'queued'
        self.job={'id':secrets.token_hex(12),'grant_id':g['id'],'reason':reason.strip(),
                  'status':status,'expires':min(g['expires'],now+(SELECTION_TTL if g['region'] else REQUEST_TTL))}
        return {'id':self.job['id'],'status':status,'message':'Local owner must choose Select region in Screen settings; no picker opens automatically. Poll screenshot_status; do not resubmit.' if g['region'] else 'Poll screenshot_status; do not resubmit.'}

    def select_region(self,principal,sid,decision):
        """Only called by the explicit local dashboard action for this job."""
        self._expire()
        g=self.grant;j=self.job
        if not g or g['principal']!=principal or not g['region'] or not j or j['id']!=sid or j['grant_id']!=g['id'] or j['status']!='awaiting selection':
            raise ValueError('Region request unavailable or revoked')
        if decision not in ('select','decline'):raise ValueError('Invalid selection decision')
        j['status']='queued' if decision=='select' else 'failed'
        j['expires']=min(g['expires'],self.clock()+REQUEST_TTL)

    def claim(self,principal,backend='wayland',helper_id=None):
        """Local native helper heartbeat and atomic single claim."""
        if not isinstance(backend,str) or backend not in BACKENDS:raise ValueError('Unsupported screen backend')
        if helper_id is not None and (not isinstance(helper_id,str) or not re.fullmatch(r'[0-9a-f]{32}',helper_id)):
            raise ValueError('Invalid local helper identity')
        self._expire()
        if self.clock()<self.helper_until and (self.helper_backend,self.helper_id)!=(backend,helper_id):return None
        self.helper_backend=backend;self.helper_id=helper_id;self.helper_until=self.clock()+HELPER_TTL
        if not self.grant or self.grant['principal']!=principal:
            return None
        if not self.job or self.job['status']!='queued': return None
        self.job['status']='capturing'
        return {'id':self.job['id'],'reason':self.job['reason'],'max_bytes':self.grant['max_bytes'],'output':self.grant['output'],'region':self.grant['region'],'backend':self.grant['backend']}

    def keepalive(self,principal,sid,helper_id=None):
        """Extend only the already claimed live job, never claim another one."""
        self._expire()
        g=self.grant;j=self.job
        if not g or g['principal']!=principal or g['helper_id']!=helper_id or not j or j['id']!=sid or j['grant_id']!=g['id'] or j['status']!='capturing':
            return False
        self.helper_until=self.clock()+HELPER_TTL
        return True

    def complete(self,principal,sid,encoded=None,helper_id=None):
        self._expire()
        g=self.grant;j=self.job
        if not g or g['principal']!=principal or g['helper_id']!=helper_id or not j or j['id']!=sid or j['grant_id']!=g['id'] or j['status']!='capturing':
            raise ValueError('Screenshot request unavailable or revoked')
        if encoded is None:
            j['status']='failed';return
        if not isinstance(encoded,str) or len(encoded)>4*((g['max_bytes']+2)//3):
            raise ValueError('Screenshot too large')
        try: raw=base64.b64decode(encoded,validate=True)
        except (ValueError,UnicodeError): raise ValueError('Invalid screenshot encoding')
        if not 4<=len(raw)<=g['max_bytes'] or not raw.startswith(b'\xff\xd8\xff') or not raw.endswith(b'\xff\xd9'):
            raise ValueError('Invalid JPEG screenshot')
        j.update(status='success',data=encoded,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),expires=min(g['expires'],self.clock()+120))

    def release_helper(self,helper_id):
        """Only the current local helper may release its lease."""
        self._expire()
        if helper_id is None or helper_id!=self.helper_id:return False
        self.revoke()
        self.helper_until=0;self.helper_backend=None;self.helper_id=None
        return True

    def result(self,principal,workspace,sid):
        self._expire()
        g=self.grant;j=self.job
        if not g or g['principal']!=principal or g['workspace_id']!=workspace or not j or j['id']!=sid or j['grant_id']!=g['id']:
            raise ValueError('Screenshot unavailable, expired or not authorized')
        metadata={'id':sid,'status':j['status']}
        if j['status']=='success':metadata.update(size=j['size'],sha256=j['sha256'],mimeType='image/jpeg')
        result=[{'type':'text','text':json.dumps(metadata)}]
        if j['status']=='success':
            result.append({'type':'image','mimeType':'image/jpeg','data':j['data']})
        return result

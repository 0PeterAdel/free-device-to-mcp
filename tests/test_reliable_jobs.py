import sys
import tempfile
import threading
import time
import unittest
from collections import deque
from types import SimpleNamespace
from prototype import free_device_to_mcp as m

class ReliableJobs(unittest.TestCase):
    def setUp(self):
        self.s=SimpleNamespace(jobs={},jobs_lock=threading.Lock(),deadline=time.monotonic()+90,
            full_until=time.monotonic()+90,tokens={'test':{'exp':time.monotonic()+90}},
            audit=deque(maxlen=200),audit_lock=threading.Lock(),audit_seq=0,completed=0)
        self.addCleanup(self.cleanup_jobs)

    def cleanup_jobs(self):
        with self.s.jobs_lock:
            self.s.deadline=time.monotonic()
        end=time.monotonic()+6
        while time.monotonic()<end:
            with self.s.jobs_lock:
                if not any(j['status'] in ('running','cancelling') for j in self.s.jobs.values()): return
            time.sleep(.05)

    def args(self,code,**kwargs):
        return dict(argv=[sys.executable,'-I','-u','-c',code],cwd=tempfile.gettempdir(),reason='synthetic test',**kwargs)

    def until(self,jid,predicate,seconds=10):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            result=m.job_status(self.s,jid)
            if predicate(result): return result
            time.sleep(.05)
        self.fail('job condition not reached: '+str(m.job_status(self.s,jid)))

    def done(self,jid,seconds=10):
        return self.until(jid,lambda j:j['status'] not in m.ACTIVE_STATES,seconds)

    def test_live_output_and_pagination(self):
        a=self.args("import time; print('first',flush=True); time.sleep(1); print('x'*20000)",request_id='live-output-1')
        start=time.monotonic()
        jid=m.queue_command(self.s,a)['id']
        self.assertLess(time.monotonic()-start,1)
        live=self.until(jid,lambda j:'first' in j['stdout'])
        self.assertEqual(live['status'],'running')
        self.assertEqual(m.queue_command(self.s,a)['id'],jid)
        final=self.done(jid)
        self.assertEqual(final['status'],'success')
        self.assertTrue(final['stdout_has_more'])
        page=m.job_status(self.s,jid,final['stdout_next_offset'])
        self.assertTrue(page['stdout'].startswith('x'))
        self.assertEqual(m.list_commands(self.s)['jobs'][0]['id'],jid)

    def test_timeout_and_cancel(self):
        jid=m.queue_command(self.s,self.args('import time; time.sleep(8)',timeout_seconds=1))['id']
        result=self.done(jid)
        self.assertEqual(result['status'],'timed_out')
        self.assertTrue(result['timed_out'])
        jid=m.queue_command(self.s,self.args("import time; print('ready',flush=True); time.sleep(8)"))['id']
        self.until(jid,lambda j:'ready' in j['stdout'])
        self.assertEqual(m.cancel_command(self.s,jid)['status'],'cancelling')
        self.assertEqual(self.done(jid)['status'],'cancelled')

    def test_review_and_invalid_timeout(self):
        self.s.full_until=0
        for t in (0,901,True,'60'):
            with self.assertRaises(ValueError):m.queue_command(self.s,self.args('print(1)',timeout_seconds=t))
        j=m.queue_command(self.s,self.args('print(1)',timeout_seconds=300))
        self.assertEqual(j['status'],'awaiting approval')
        self.assertEqual(m.cancel_command(self.s,j['id'])['status'],'cancelled')

    def test_retention_and_dedup(self):
        self.s.full_until=0
        args=self.args('print(1)',request_id='retained-key')
        j=m.queue_command(self.s,args)
        m.cancel_command(self.s,j['id'])
        for i in range(m.MAX_JOBS+5):
            jid=m.queue_command(self.s,self.args('print(2)'))['id']
            m.cancel_command(self.s,jid)
        self.assertLessEqual(len(self.s.jobs),m.MAX_JOBS)
        with self.assertRaisesRegex(ValueError,'not repeated'):m.queue_command(self.s,args)

    def test_request_id_conflict(self):
        self.s.full_until=0
        m.queue_command(self.s,self.args('print(1)',request_id='same-key'))
        with self.assertRaisesRegex(ValueError,'different arguments'):
            m.queue_command(self.s,self.args('print(2)',request_id='same-key'))

    @unittest.skipUnless(sys.platform.startswith('linux'),'long regression on Linux')
    def test_exceeds_previous_twenty_second_limit(self):
        jid=m.queue_command(self.s,self.args("import time; time.sleep(21); print('long-ok')",timeout_seconds=30))['id']
        result=self.done(jid,35)
        self.assertEqual(result['status'],'success')
        self.assertEqual(result['stdout'].strip(),'long-ok')
        self.assertGreaterEqual(result['duration_ms'],21000)

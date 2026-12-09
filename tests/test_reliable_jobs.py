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

    def test_live_utf8_output_character_pagination(self):
        # Write bytes explicitly to avoid Windows console encoding/newline translation.
        # The first flush crosses a character page boundary while still running.
        expected = "éع" * (m.OUTPUT_PAGE // 2 + 5) + "終"
        # Generate repeated UTF-8 bytes in the child rather than an oversized argv.
        code = ("import sys,time;sys.stdout.buffer.write(bytes([195,169,216,185])*"
                + str(m.OUTPUT_PAGE // 2 + 5)
                + ");sys.stdout.buffer.flush();time.sleep(2);"
                "sys.stdout.buffer.write(bytes([231,181,130]));sys.stdout.buffer.flush()")
        jid = m.queue_command(self.s, self.args(code))["id"]
        live = self.until(jid, lambda j: j["stdout_has_more"])
        self.assertEqual(live["status"], "running")
        self.assertEqual(live["stdout"], expected[:m.OUTPUT_PAGE])
        self.assertEqual(live["stdout_next_offset"], m.OUTPUT_PAGE)
        final = self.done(jid)
        self.assertEqual(final["status"], "success")
        self.assertFalse(final["truncated"])
        self.assertFalse(final["output_incomplete"])
        pages, offset = [], 0
        while True:
            page = m.job_status(self.s, jid, offset)
            pages.append(page["stdout"])
            self.assertEqual(page["stdout_next_offset"], offset + len(page["stdout"]))
            self.assertEqual(page["stdout_available_chars"], len(expected))
            if not page["stdout_has_more"]:
                break
            self.assertGreater(page["stdout_next_offset"], offset)
            offset = page["stdout_next_offset"]
        self.assertEqual("".join(pages), expected)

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

    def test_request_id_length_boundaries(self):
        self.s.full_until = 0
        for key in ("a" * 7, "a" * 65, "invalid!", "é" * 8):
            with self.subTest(rejected=key):
                with self.assertRaisesRegex(ValueError, "Invalid request_id"):
                    m.queue_command(self.s, self.args("print(1)", request_id=key))
                with self.assertRaisesRegex(ValueError, "Invalid request_id"):
                    m.list_commands(self.s, request_id=key)
        self.assertEqual(len(self.s.jobs), 0)
        for key in ("Ab09_-xy", "a" * 64):
            with self.subTest(accepted=key):
                job = m.queue_command(self.s, self.args("print(1)", request_id=key))
                self.assertEqual(job["status"], "awaiting approval")
                self.assertEqual([j["id"] for j in m.list_commands(self.s, request_id=key)["jobs"]], [job["id"]])
                self.assertEqual(m.cancel_command(self.s, job["id"])["status"], "cancelled")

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

    def test_workspace_queue_and_scoped_request_ids(self):
        a=m.create_workspace(self.s,'Project A')['id']
        b=m.create_workspace(self.s,'Project B')['id']
        first=m.queue_command(self.s,self.args("import time;print('first',flush=True);time.sleep(1.5)",workspace_id=a,request_id='shared-key'))
        self.until(first['id'],lambda j:'first' in j['stdout'])
        second_args=self.args("print('second')",workspace_id=b,request_id='shared-key')
        second=m.queue_command(self.s,second_args)
        self.assertEqual(second['status'],'queued')
        self.assertEqual(second['approval'],'full_access')
        self.assertIn('No additional approval is required',second['message'])
        self.assertNotEqual(first['id'],second['id'])
        self.assertEqual(m.queue_command(self.s,second_args)['id'],second['id'])
        self.assertEqual([j['id'] for j in m.list_commands(self.s,a)['jobs']],[first['id']])
        self.assertEqual([j['id'] for j in m.list_commands(self.s,b)['jobs']],[second['id']])
        self.assertEqual(self.done(first['id'])['status'],'success')
        self.assertEqual(self.done(second['id'])['stdout'].strip(),'second')

    def test_queued_access_change_requires_fresh_review(self):
        first=m.queue_command(self.s,self.args("import time;print('started',flush=True);time.sleep(1.5)"))
        self.until(first['id'],lambda j:'started' in j['stdout'])
        second=m.queue_command(self.s,self.args("print('must-not-run')"))
        self.assertEqual(second['status'],'queued')
        with self.s.jobs_lock:
            self.s.grant_epoch=1
        self.done(first['id'])
        state=self.until(second['id'],lambda j:j['status']=='awaiting approval')
        self.assertEqual(state['stdout'],'')
        self.assertEqual(m.cancel_command(self.s,second['id'])['status'],'cancelled')

    def test_cancel_queued_job_never_starts(self):
        first=m.queue_command(self.s,self.args("import time;time.sleep(1)"))
        second=m.queue_command(self.s,self.args("print('must-not-run')"))
        self.assertEqual(second['status'],'queued')
        self.assertEqual(m.cancel_command(self.s,second['id'])['status'],'cancelled')
        self.done(first['id'])
        self.assertEqual(m.job_status(self.s,second['id'])['stdout'],'')

    def test_workspace_bounds_and_discovery(self):
        with self.assertRaises(ValueError):m.create_workspace(self.s,'')
        with self.assertRaises(ValueError):m.queue_command(self.s,self.args('print(1)',workspace_id='nonexistent'))
        caps=m.capabilities(self.s)
        self.assertEqual(caps['execution_parallelism'],1)
        self.assertFalse(caps['restart_recovery'])
        for i in range(m.MAX_WORKSPACES-1):m.create_workspace(self.s,'Project '+str(i))
        with self.assertRaises(ValueError):m.create_workspace(self.s,'overflow')
        self.assertEqual(len(m.list_workspaces(self.s)['workspaces']),m.MAX_WORKSPACES)

    def test_job_list_pagination(self):
        self.s.full_until=0
        for i in range(35):
            jid=m.queue_command(self.s,self.args('print(1)'))['id']
            m.cancel_command(self.s,jid)
        first=m.list_commands(self.s,'default')
        second=m.list_commands(self.s,'default',first['next_offset'])
        self.assertEqual(len(first['jobs']),32)
        self.assertEqual(len(second['jobs']),3)
        self.assertIsNone(second['next_offset'])
        self.assertFalse({j['id'] for j in first['jobs']}&{j['id'] for j in second['jobs']})

    def test_queue_reserves_review_capacity(self):
        # Hold an executing slot without a subprocess so every new automatic
        # request queues; the entire queue may need fresh local review.
        self.s.jobs['fixture-running']={'id':'fixture-running','status':'running','expires':self.s.deadline}
        self.addCleanup(lambda:self.s.jobs.pop('fixture-running',None))
        for i in range(m.MAX_PENDING):
            self.assertEqual(m.queue_command(self.s,self.args('print(1)'))['status'],'queued')
        self.s.full_until=0
        with self.assertRaisesRegex(ValueError,'capacity'):
            m.queue_command(self.s,self.args('print(2)'))
        self.s.jobs.pop('fixture-running')
        m.schedule_next(self.s)
        self.assertEqual(sum(j['status']=='awaiting approval' for j in self.s.jobs.values()),m.MAX_PENDING)


    def test_request_recovery_after_cwd_removed(self):
        from pathlib import Path
        self.s.full_until=0
        self.s.bridge_instance='a'*24
        with tempfile.TemporaryDirectory() as root:
            args={**self.args('print(1)',request_id='moved-cwd-01',expected_bridge_instance='a'*24),'cwd':root}
            first=m.queue_command(self.s,args)
            m.cancel_command(self.s,first['id'])
        self.assertFalse(Path(root).exists())
        replay=m.queue_command(self.s,args)
        self.assertEqual(first['id'],replay['id'])
        self.assertTrue(replay['deduplicated'])
        self.assertEqual(replay['workspace_id'],first['workspace_id'])
        self.assertEqual(replay['bridge_instance'],'a'*24)
        with self.assertRaisesRegex(ValueError,'Bridge instance'):
            m.queue_command(self.s,{**args,'expected_bridge_instance':'b'*24})
        self.assertEqual(len(self.s.jobs),1)

    def test_exact_request_lookup_is_workspace_scoped(self):
        self.s.full_until=0
        a=m.create_workspace(self.s,'A')['id']
        b=m.create_workspace(self.s,'B')['id']
        first=m.queue_command(self.s,self.args('print(1)',workspace_id=a,request_id='shared-key-01'))
        second=m.queue_command(self.s,self.args('print(2)',workspace_id=b,request_id='shared-key-01'))
        self.assertEqual([x['id'] for x in m.list_commands(self.s,a,request_id='shared-key-01')['jobs']],[first['id']])
        self.assertEqual([x['id'] for x in m.list_commands(self.s,b,request_id='shared-key-01')['jobs']],[second['id']])
        self.assertEqual(m.list_commands(self.s,a,request_id='missing-key-01')['jobs'],[])
        with self.assertRaises(ValueError):m.list_commands(self.s,request_id='bad')

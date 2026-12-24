import os
import time
import unittest
from unittest.mock import patch

from nse_research.local_models import _Worker, _thread_config, dense_backend, exact_inner_product


def fake_worker(connection,kind,path,backend):
    connection.send(("ready",None))
    try:
        while True:
            q,texts=connection.recv()
            connection.send(("scores",[float(i) for i in range(len(texts))]))
    except EOFError:
        pass
    finally:
        connection.close()


def failed_worker(connection,kind,path,backend):
    connection.send(("ready",None))
    connection.recv()
    os._exit(7)


def stalled_worker(connection,kind,path,backend):
    connection.send(("ready",None))
    connection.recv()
    time.sleep(30)


def failed_start(connection,kind,path,backend):
    os._exit(8)


class WorkerTests(unittest.TestCase):
    def test_numpy_exact_cosine(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("optional NumPy not installed")
        result=exact_inner_product([[1.,0.],[0.,1.],[-1.,0.]],[[1.,0.]])
        self.assertEqual(result,[1.,0.,-1.])
        with self.assertRaises(ValueError):
            exact_inner_product([[2.,0.]],[[1.,0.]])

    def test_backend_and_limits(self):
        with patch.dict(os.environ,{},clear=True),patch("platform.system",return_value="Darwin"):
            self.assertEqual(dense_backend(),"numpy")
            self.assertEqual(dense_backend("faiss"),"faiss")
            _thread_config()
            self.assertEqual(os.environ["OMP_NUM_THREADS"],"1")
            self.assertEqual(os.environ["TOKENIZERS_PARALLELISM"],"false")
            self.assertEqual(os.environ["HF_HUB_OFFLINE"],"1")
        with self.assertRaises(ValueError):
            dense_backend("unknown")

    def test_persistent_worker(self):
        worker=_Worker("dense","fixture","numpy",target=fake_worker,timeout=5)
        try:
            self.assertEqual(worker.rank("x",["a","b"]),[0.,1.])
            self.assertEqual(worker.rank("x",["c"]),[0.])
        finally:
            worker.close()
        self.assertFalse(worker.process.is_alive())

    def test_exit_cannot_kill_parent(self):
        worker=_Worker("dense","fixture","numpy",target=failed_worker,timeout=5)
        with self.assertRaises(RuntimeError):
            worker.rank("x",["a"])
        self.assertFalse(worker.process.is_alive())
        with self.assertRaises(RuntimeError):
            worker.rank("x",["a"])

    def test_exit_before_ready(self):
        with self.assertRaises(RuntimeError):
            _Worker("dense","fixture","numpy",target=failed_start,timeout=5)

    def test_timeout_terminates_worker(self):
        worker=_Worker("dense","fixture","numpy",target=stalled_worker,timeout=5)
        try:
            worker.timeout=.1
            with self.assertRaises(RuntimeError):
                worker.rank("x",["a"])
            self.assertFalse(worker.process.is_alive())
        finally:
            worker.close()

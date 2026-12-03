# This project image contains the frozen Chess executable, match runner, strength
# helper, native learning wheel, and audit helper used by this bootstrap.
FROM us-central1-docker.pkg.dev/mshogi/mshogi-experiments/bootstrap@sha256:e2d365d7df80f2fb9ae8dffa405597f8639882c947636b875dce8347a6c9db85
COPY bootstrap /opt/mshogi/tools/learning/bootstrap
COPY generate.py trainer.py train.py network.py lifecycle.py /opt/mshogi/tools/learning/

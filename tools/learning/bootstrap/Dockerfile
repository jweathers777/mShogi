# This project image contains the frozen Chess executable, match runner, strength
# helper, native learning wheel, and audit helper used by this bootstrap.
FROM us-central1-docker.pkg.dev/mshogi/mshogi-experiments/bootstrap@sha256:fffc4bb91661e2a92dc35f7fd91a84244a0fabb901732f7d88534b177bdfde88
COPY bootstrap /opt/mshogi/tools/learning/bootstrap
COPY generate.py trainer.py train.py network.py lifecycle.py /opt/mshogi/tools/learning/

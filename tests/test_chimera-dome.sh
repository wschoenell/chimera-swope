#!/bin/bash
set -xe
chimera-dome  --config ../etc/chimera_ccd.config -v --info
chimera-dome  --config ../etc/chimera_ccd.config -v --version
chimera-dome  --config ../etc/chimera_ccd.config -v --track
chimera-dome  --config ../etc/chimera_ccd.config -v --stand
# chimera-dome  --config ../etc/chimera_ccd.config -v --light-on
# chimera-dome  --config ../etc/chimera_ccd.config -v --light-off
chimera-dome  --config ../etc/chimera_ccd.config -v --to=89
chimera-dome  --config ../etc/chimera_ccd.config -v --close-slit
chimera-dome  --config ../etc/chimera_ccd.config -v --open-slit

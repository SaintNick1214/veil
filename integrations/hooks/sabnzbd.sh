#!/bin/sh
# Configure ODRM_BIN and ODRM_QUEUE_CONFIG in the service environment.
# No arguments or shell fragments from the job are executed.
exec "${ODRM_BIN:-odrm}" queue hook sabnzbd

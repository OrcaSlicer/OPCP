// Package opcp embeds the OPCP JSON Schema, so a Go implementation validates messages against the
// exact schema of the specification commit it was built with.
package opcp

import "embed"

const MessageSchemaFile = "orca_printer_comm_v1_1.schema.json"

//go:embed orca_printer_comm_v1_1.schema.json
var Files embed.FS

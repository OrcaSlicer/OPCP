// Package opcp embeds the OPCP JSON Schemas, so a Go implementation validates messages against the
// exact schemas of the specification commit it was built with.
package opcp

import "embed"

const (
	MessageSchemaFile  = "orca_printer_comm_v1_1.schema.json"
	ManifestSchemaFile = "orca_capability_manifest_v1_1.schema.json"
	TopologySchemaFile = "orca_topology_v1.schema.json"
	FilamentSchemaFile = "orca_filament_v1.schema.json"
)

//go:embed orca_printer_comm_v1_1.schema.json orca_capability_manifest_v1_1.schema.json orca_topology_v1.schema.json orca_filament_v1.schema.json
var Files embed.FS

# /// script
# dependencies = []
# 
# [tool.griptape-nodes]
# name = "dbs_template_still_projection"
# schema_version = "0.21.0"
# engine_version_created_with = "0.115.0"
# node_libraries_referenced = [["DBS Library", "0.1.0"], ["Griptape Nodes Library", "0.92.1"]]
# node_types_used = [["DBS Library", "DbsFitScene"], ["DBS Library", "DbsMoGeGeometry"], ["DBS Library", "DbsNukeExport"], ["DBS Library", "DbsSegmentLabels"], ["Griptape Nodes Library", "EndFlow"], ["Griptape Nodes Library", "StartFlow"]]
# description = "One plate frame -> Nuke projection setup (.nk + USD): MoGe-2 geometry, SAM 3 labels, fitted floor, walls and objects. Fill plate_path and run."
# is_griptape_provided = false
# is_template = true
# is_internal = false
# creation_date = 2026-12-07T09:06:54.085524Z
# last_modified_date = 2026-12-07T09:14:07.774286Z
# workflow_shape = "{\"inputs\":{\"Inputs\":{\"exec_out\":{\"name\":\"exec_out\",\"tooltip\":\"Connection to the next node in the execution chain\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":false,\"mode_allowed_output\":true,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Flow Out\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"plate_path\":{\"name\":\"plate_path\",\"tooltip\":\"One frame of the plate sequence on disk (name.1500.png...). Its frame number is the projection frame.\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"fileSystemPicker\":{\"allowFiles\":true,\"allowDirectories\":false,\"allowSequences\":false,\"multiple\":false,\"fileExtensions\":[\".png\",\".jpg\",\".jpeg\",\".exr\",\".tif\",\".tiff\",\".dpx\"],\"workspaceOnly\":false,\"allowCreate\":false,\"allowRename\":false}},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"label_preset\":{\"name\":\"label_preset\",\"tooltip\":\"What to look for in the plate: urban, interior, exterior or all.\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":\"urban\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"simple_dropdown\":[\"urban\",\"interior\",\"exterior\",\"all\"]},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"geometry\":{\"name\":\"geometry\",\"tooltip\":\"How objects are built: shapes, boxes, cards or relief.\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":\"shapes\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{\"simple_dropdown\":[\"shapes\",\"boxes\",\"cards\",\"relief\"]},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"file_prefix\":{\"name\":\"file_prefix\",\"tooltip\":\"Name prefix of the files written. Empty: named after the plate (shot.1500.png -> shot_1500).\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":\"\",\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":true,\"ui_options\":{},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null}}},\"outputs\":{\"Outputs\":{\"exec_in\":{\"name\":\"exec_in\",\"tooltip\":\"Control path when the flow completed successfully\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Succeeded\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"failed\":{\"name\":\"failed\",\"tooltip\":\"Control path when the flow failed\",\"type\":\"parametercontroltype\",\"input_types\":[\"parametercontroltype\"],\"output_type\":\"parametercontroltype\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"parameter_render_location\":\"top\",\"display_name\":\"Failed\"},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"was_successful\":{\"name\":\"was_successful\",\"tooltip\":\"Indicates whether it completed without errors.\",\"type\":\"bool\",\"input_types\":[\"bool\"],\"output_type\":\"bool\",\"default_value\":false,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":false,\"mode_allowed_property\":true,\"mode_allowed_output\":false,\"ui_options\":{},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"result_details\":{\"name\":\"result_details\",\"tooltip\":\"Details about the operation result\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":false,\"mode_allowed_output\":false,\"ui_options\":{\"multiline\":true,\"placeholder_text\":\"Details about the completion or failure will be shown here.\"},\"settable\":false,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":\"Status\"},\"nk_file\":{\"name\":\"nk_file\",\"tooltip\":\"The Nuke script.\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":false,\"ui_options\":{},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null},\"usd_file\":{\"name\":\"usd_file\",\"tooltip\":\"The USD scene.\",\"type\":\"str\",\"input_types\":[\"str\"],\"output_type\":\"str\",\"default_value\":null,\"tooltip_as_input\":null,\"tooltip_as_property\":null,\"tooltip_as_output\":null,\"mode_allowed_input\":true,\"mode_allowed_property\":true,\"mode_allowed_output\":false,\"ui_options\":{},\"settable\":true,\"is_user_defined\":true,\"private\":false,\"parent_container_name\":null,\"parent_element_name\":null}}}}"
# 
# ///

import argparse
import asyncio
import json
import logging
from griptape_nodes.bootstrap.workflow_executors.local_workflow_executor import LocalWorkflowExecutor
from griptape_nodes.bootstrap.workflow_executors.workflow_executor import WorkflowExecutor
from griptape_nodes.node_library.library_registry import IconVariant, NodeDeprecationMetadata, NodeMetadata
from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest
from griptape_nodes.retained_mode.events.library_events import RegisterLibraryFromFileRequest
from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
from griptape_nodes.retained_mode.events.parameter_events import AddParameterToNodeRequest, AlterParameterDetailsRequest, SetParameterValueRequest
from griptape_nodes.retained_mode.griptape_nodes import GriptapeNodes
from griptape_nodes.serialization.values import decode_value
from typing import Any

async def build_workflow() -> None:
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='DBS Library', perform_discovery_if_not_found=True))
    await GriptapeNodes.ahandle_request(RegisterLibraryFromFileRequest(library_name='Griptape Nodes Library', perform_discovery_if_not_found=True))
    # Every unique parameter value, stored once and keyed by a hash of its content.
    # Values that aren't plain data carry a '$type' naming their class; decode_value rebuilds them.
    top_level_unique_values_dict = {'12ae32cb1ec02d01eda3581b127c1fee': '', 'fc9cc7f9bdb41dba7d4ab24346f3dd80': 'urban', '5cb21bb4031512cf992411dfd03e659c': 'shapes', 'fea2de8a16496209f54ae189d59fa947': '', '617428c9671e16e85e20f8501cf83a18': 'facebook/sam3', 'a976726b1d1bda3e1f271287f3aa7229': 0.35, 'fcbcf165908dd18a9e49f7ff27810176': False, 'c136e4a0ff969cfac2d9d2424698a4f3': 'Ruicheng/moge-2-vitl-normal', '8aed642bf5118b9d3c859bd4be35ecac': 0.0, '19581e27de7ced00ff1ce50b2047e7a5': 9, '4b227777d4dd1fc61c6f884f48641d02': 4}
    # Create the Flow, then do work within it as context.
    flow0_name = (await GriptapeNodes.ahandle_request(CreateFlowRequest(parent_flow_name=None, flow_name='ControlFlow_1', metadata={}))).flow_name
    with GriptapeNodes.ContextManager().flow(flow0_name):
        node0_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='StartFlow', specific_library_name='Griptape Nodes Library', node_name='Inputs', metadata={'position': {'x': -1400, 'y': 300}, 'library_node_metadata': {'category': 'workflows', 'description': 'Define the start of a workflow and pass parameters into the flow', 'display_name': 'Start Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'StartFlow', 'showaddparameter': True}, initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='plate_path', default_value='', tooltip='One frame of the plate sequence on disk (name.1500.png...). Its frame number is the projection frame.', type='str', input_types=['str'], output_type='str', ui_options={'fileSystemPicker': {'allowFiles': True, 'allowDirectories': False, 'allowSequences': False, 'multiple': False, 'fileExtensions': ['.png', '.jpg', '.jpeg', '.exr', '.tif', '.tiff', '.dpx'], 'workspaceOnly': False, 'allowCreate': False, 'allowRename': False}}, mode_allowed_input=False, traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='label_preset', default_value='urban', tooltip='What to look for in the plate: urban, interior, exterior or all.', type='str', input_types=['str'], output_type='str', ui_options={'simple_dropdown': ['urban', 'interior', 'exterior', 'all']}, mode_allowed_input=False, traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='geometry', default_value='shapes', tooltip='How objects are built: shapes, boxes, cards or relief.', type='str', input_types=['str'], output_type='str', ui_options={'simple_dropdown': ['shapes', 'boxes', 'cards', 'relief']}, mode_allowed_input=False, traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='file_prefix', default_value='', tooltip='Name prefix of the files written. Empty: named after the plate (shot.1500.png -> shot_1500).', type='str', input_types=['str'], output_type='str', ui_options={}, mode_allowed_input=False, traits=[], initial_setup=True))
        node1_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='DbsSegmentLabels', specific_library_name='DBS Library', node_name='Labels', metadata={'position': {'x': -500, 'y': 900}, 'library_node_metadata': {'category': 'dbs/geometry', 'description': 'SAM3 masks for a whole label preset (floor, walls, objects) in one pass -> seg.npz + labels.json for DBS Fit Scene', 'display_name': 'DBS Segment Labels', 'tags': None, 'icon': None, 'color': None, 'group': None, 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'DBS Library', 'node_type': 'DbsSegmentLabels'}, initial_setup=True))).node_name
        node2_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='DbsMoGeGeometry', specific_library_name='DBS Library', node_name='MoGe', metadata={'position': {'x': -500, 'y': 0}, 'library_node_metadata': {'category': 'dbs/geometry', 'description': "One plate frame -> metric points, depth, normals and camera with MoGe-2 (writes DBS_SceneProjection's geo.npz / geo.json / geo.exr)", 'display_name': 'DBS MoGe Geometry', 'tags': None, 'icon': None, 'color': None, 'group': None, 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'DBS Library', 'node_type': 'DbsMoGeGeometry'}, initial_setup=True))).node_name
        node3_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='DbsFitScene', specific_library_name='DBS Library', node_name='Fit', metadata={'position': {'x': 400, 'y': 300}, 'library_node_metadata': {'category': 'dbs/geometry', 'description': "MoGe geometry (+ optional labelled masks) -> projection camera, floor, walls and objects with DBS_SceneProjection's fit (fit.json)", 'display_name': 'DBS Fit Scene', 'tags': None, 'icon': None, 'color': None, 'group': None, 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'DBS Library', 'node_type': 'DbsFitScene'}, initial_setup=True))).node_name
        node4_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='DbsNukeExport', specific_library_name='DBS Library', node_name='NukeExport', metadata={'position': {'x': 1300, 'y': 300}, 'library_node_metadata': {'category': 'dbs/geometry', 'description': 'DBS Fit Scene result (+ optional tracked camera and scale) -> USD scene + Nuke projection script (.nk, USD 3D system, Nuke 15+)', 'display_name': 'DBS Nuke Export', 'tags': None, 'icon': None, 'color': None, 'group': None, 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'DBS Library', 'node_type': 'DbsNukeExport'}, initial_setup=True))).node_name
        node5_name = (await GriptapeNodes.ahandle_request(CreateNodeRequest(node_type='EndFlow', specific_library_name='Griptape Nodes Library', node_name='Outputs', metadata={'position': {'x': 2200, 'y': 300}, 'library_node_metadata': {'category': 'workflows', 'description': 'Define the end of a workflow and return parameters from the flow', 'display_name': 'End Flow', 'tags': ['workflow', 'execution'], 'icon': None, 'color': None, 'group': 'create', 'deprecation': None, 'is_node_group': None, 'declarations': []}, 'library': 'Griptape Nodes Library', 'node_type': 'EndFlow', 'showaddparameter': True}, initial_setup=True))).node_name
        with GriptapeNodes.ContextManager().node(node5_name):
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='nk_file', tooltip='The Nuke script.', type='str', input_types=['str'], output_type='str', ui_options={}, mode_allowed_output=False, traits=[], initial_setup=True))
            await GriptapeNodes.ahandle_request(AddParameterToNodeRequest(parameter_name='usd_file', tooltip='The USD scene.', type='str', input_types=['str'], output_type='str', ui_options={}, mode_allowed_output=False, traits=[], initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='plate_path', target_node_name=node1_name, target_parameter_name='input_image', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='plate_path', target_node_name=node2_name, target_parameter_name='input_image', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='plate_path', target_node_name=node4_name, target_parameter_name='plate', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='label_preset', target_node_name=node1_name, target_parameter_name='preset', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='geometry', target_node_name=node3_name, target_parameter_name='geometry', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='file_prefix', target_node_name=node1_name, target_parameter_name='file_prefix', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='file_prefix', target_node_name=node2_name, target_parameter_name='file_prefix', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='file_prefix', target_node_name=node3_name, target_parameter_name='file_prefix', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='file_prefix', target_node_name=node4_name, target_parameter_name='file_prefix', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node2_name, source_parameter_name='geo_npz', target_node_name=node3_name, target_parameter_name='geo_npz', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node2_name, source_parameter_name='geo_json', target_node_name=node3_name, target_parameter_name='geo_json', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node1_name, source_parameter_name='seg_npz', target_node_name=node3_name, target_parameter_name='seg_npz', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node1_name, source_parameter_name='roles_json', target_node_name=node3_name, target_parameter_name='roles_json', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node3_name, source_parameter_name='fit_json', target_node_name=node4_name, target_parameter_name='fit_json', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node4_name, source_parameter_name='nk_file', target_node_name=node5_name, target_parameter_name='nk_file', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node4_name, source_parameter_name='usd_file', target_node_name=node5_name, target_parameter_name='usd_file', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node0_name, source_parameter_name='exec_out', target_node_name=node1_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node1_name, source_parameter_name='exec_out', target_node_name=node2_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node2_name, source_parameter_name='exec_out', target_node_name=node3_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node3_name, source_parameter_name='exec_out', target_node_name=node4_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node4_name, source_parameter_name='exec_out', target_node_name=node5_name, target_parameter_name='exec_in', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node1_name, source_parameter_name='failure', target_node_name=node5_name, target_parameter_name='failed', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node2_name, source_parameter_name='failure', target_node_name=node5_name, target_parameter_name='failed', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node3_name, source_parameter_name='failure', target_node_name=node5_name, target_parameter_name='failed', initial_setup=True))
        await GriptapeNodes.ahandle_request(CreateConnectionRequest(source_node_name=node4_name, source_parameter_name='failure', target_node_name=node5_name, target_parameter_name='failed', initial_setup=True))
        with GriptapeNodes.ContextManager().node(node0_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='plate_path', node_name=node0_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='label_preset', node_name=node0_name, value=decode_value(top_level_unique_values_dict['fc9cc7f9bdb41dba7d4ab24346f3dd80']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='geometry', node_name=node0_name, value=decode_value(top_level_unique_values_dict['5cb21bb4031512cf992411dfd03e659c']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='file_prefix', node_name=node0_name, value=decode_value(top_level_unique_values_dict['fea2de8a16496209f54ae189d59fa947']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node1_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='model', node_name=node1_name, value=decode_value(top_level_unique_values_dict['617428c9671e16e85e20f8501cf83a18']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='preset', node_name=node1_name, value=decode_value(top_level_unique_values_dict['fc9cc7f9bdb41dba7d4ab24346f3dd80']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='extra_labels', node_name=node1_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='confidence_threshold', node_name=node1_name, value=decode_value(top_level_unique_values_dict['a976726b1d1bda3e1f271287f3aa7229']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='file_prefix', node_name=node1_name, value=decode_value(top_level_unique_values_dict['fea2de8a16496209f54ae189d59fa947']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node1_name, value=decode_value(top_level_unique_values_dict['fcbcf165908dd18a9e49f7ff27810176']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node2_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='model', node_name=node2_name, value=decode_value(top_level_unique_values_dict['c136e4a0ff969cfac2d9d2424698a4f3']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='fov_x', node_name=node2_name, value=decode_value(top_level_unique_values_dict['8aed642bf5118b9d3c859bd4be35ecac']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='resolution_level', node_name=node2_name, value=decode_value(top_level_unique_values_dict['19581e27de7ced00ff1ce50b2047e7a5']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='file_prefix', node_name=node2_name, value=decode_value(top_level_unique_values_dict['fea2de8a16496209f54ae189d59fa947']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node2_name, value=decode_value(top_level_unique_values_dict['fcbcf165908dd18a9e49f7ff27810176']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node3_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='geometry', node_name=node3_name, value=decode_value(top_level_unique_values_dict['5cb21bb4031512cf992411dfd03e659c']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='step', node_name=node3_name, value=decode_value(top_level_unique_values_dict['4b227777d4dd1fc61c6f884f48641d02']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='camera_height', node_name=node3_name, value=decode_value(top_level_unique_values_dict['8aed642bf5118b9d3c859bd4be35ecac']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='file_prefix', node_name=node3_name, value=decode_value(top_level_unique_values_dict['fea2de8a16496209f54ae189d59fa947']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node3_name, value=decode_value(top_level_unique_values_dict['fcbcf165908dd18a9e49f7ff27810176']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node4_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='camera_file', node_name=node4_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='scale_json', node_name=node4_name, value=decode_value(top_level_unique_values_dict['12ae32cb1ec02d01eda3581b127c1fee']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='file_prefix', node_name=node4_name, value=decode_value(top_level_unique_values_dict['fea2de8a16496209f54ae189d59fa947']), initial_setup=True, is_output=False))
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node4_name, value=decode_value(top_level_unique_values_dict['fcbcf165908dd18a9e49f7ff27810176']), initial_setup=True, is_output=False))
        with GriptapeNodes.ContextManager().node(node5_name):
            await GriptapeNodes.ahandle_request(SetParameterValueRequest(parameter_name='was_successful', node_name=node5_name, value=decode_value(top_level_unique_values_dict['fcbcf165908dd18a9e49f7ff27810176']), initial_setup=True, is_output=False))

def execute_workflow(input: dict, *, workflow_executor: WorkflowExecutor | None=None, **kwargs: Any) -> dict | None:
    return asyncio.run(aexecute_workflow(input=input, workflow_executor=workflow_executor, **kwargs))

async def aexecute_workflow(input: dict, *, workflow_executor: WorkflowExecutor | None=None, **kwargs: Any) -> dict | None:
    if workflow_executor is None:
        workflow_executor = LocalWorkflowExecutor(skip_library_loading=True, workflows_to_register=[__file__], **kwargs)
    async with workflow_executor as executor:
        GriptapeNodes.ContextManager().push_workflow(file_path=__file__)
        await build_workflow()
        await executor.arun(flow_input=input, **kwargs)
    return executor.output

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    LocalWorkflowExecutor.add_cli_arguments(parser)
    parser.add_argument('--json-input', default=None, help='JSON string containing parameter values. Takes precedence over individual parameter arguments if provided.')
    parser.add_argument('--exec_out', dest='exec_out', default=None, help='Connection to the next node in the execution chain')
    parser.add_argument('--plate_path', dest='plate_path', default=None, help='One frame of the plate sequence on disk (name.1500.png...). Its frame number is the projection frame.')
    parser.add_argument('--label_preset', dest='label_preset', default=None, help='What to look for: urban, interior, exterior or all.')
    parser.add_argument('--geometry', dest='geometry', default=None, help='shapes, boxes, cards or relief.')
    parser.add_argument('--file_prefix', dest='file_prefix', default=None, help='Name prefix of the files written.')
    args = parser.parse_args()
    flow_input = {}
    if args.json_input is not None:
        flow_input = json.loads(args.json_input)
    if args.json_input is None:
        if 'Inputs' not in flow_input:
            flow_input['Inputs'] = {}
        if args.exec_out is not None:
            flow_input['Inputs']['exec_out'] = args.exec_out
        if args.plate_path is not None:
            flow_input['Inputs']['plate_path'] = args.plate_path
        if args.label_preset is not None:
            flow_input['Inputs']['label_preset'] = args.label_preset
        if args.geometry is not None:
            flow_input['Inputs']['geometry'] = args.geometry
        if args.file_prefix is not None:
            flow_input['Inputs']['file_prefix'] = args.file_prefix
    executor = LocalWorkflowExecutor.from_cli_args(args, skip_library_loading=True, workflows_to_register=[__file__])
    workflow_output = execute_workflow(input=flow_input, workflow_executor=executor)
    print(workflow_output)

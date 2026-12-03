import unittest
from unittest.mock import AsyncMock, patch

from api import camera_router as router
from services import camera_processor as processor


class TestBackgroundGestures(unittest.IsolatedAsyncioTestCase):
    async def test_no_viewer_no_enrollment_detects_hands_only(self):
        state = processor.CameraStreamState("device", mode="raw")
        policy = {**processor.camera_watch_policy.get(), "rotation_deg": 0, "gesture_control": True}
        gesture = [{"gesture": "Thumb_Up", "confidence": .9}]
        action = AsyncMock(return_value=True)
        with (
            patch.object(processor.camera_watch_policy, "get", return_value=policy),
            patch.object(processor.camera_vision_ai, "detect_gestures_jpeg", return_value=gesture),
            patch.object(processor.owner_face_service, "detect_owner") as face,
            patch.object(processor, "_gesture_action_callback", action),
        ):
            await state.update_frame(b"frame")
            await state._gesture_task
            action.assert_awaited_once_with("device", "Thumb_Up", b"frame")
            face.assert_not_called()
            policy["gesture_control"] = False
            state._last_gesture_check_ts = 0
            await state.update_frame(b"second")
            self.assertEqual(action.await_count, 1)

    async def test_enrolled_owner_detection_only_during_sample_or_processed_live(self):
        state = processor.CameraStreamState("device")
        with patch.object(processor.owner_face_service, "status", return_value={"enrolled": True}):
            self.assertFalse(state._should_check_faces(100))
            state.watch_sampling = 1
            self.assertTrue(state._should_check_faces(100))
            state.watch_sampling = 0
            self.assertFalse(state._should_check_faces(100))
            state.viewer_count = 1
            self.assertTrue(state._should_check_faces(100))
            state.mode = "raw"
            self.assertFalse(state._should_check_faces(100))

    async def test_held_gesture_requires_release_before_next_action(self):
        for first, second in (("Victory", "Thumb_Up"), ("Thumb_Up", "Victory")):
            with self.subTest(first=first):
                state = processor.CameraStreamState("device")
                action = AsyncMock(return_value=True)

                async def observe(timestamp, name):
                    state.latest_gestures = [{"gesture": name, "confidence": .9}] if name else []
                    await state._maybe_trigger_gesture(timestamp, b"frame", {"gesture_control": True})

                with patch.object(processor, "_gesture_action_callback", action):
                    await observe(100, first)
                    state.clear_detections()
                    await observe(150, first)
                    await observe(151, None)
                    await observe(152, first)
                    await observe(153, second)
                    action.assert_awaited_once_with("device", first, b"frame")

                    await observe(154, None)
                    await observe(155, "Open_Palm")
                    await observe(156, second)
                    await observe(157, None)
                    await observe(158, None)
                    await observe(159, second)
                    self.assertEqual([c.args[1] for c in action.await_args_list], [first, second, second])

    async def test_failed_inference_does_not_release_held_gesture(self):
        state = processor.CameraStreamState("device")
        pose = [{"gesture": "Victory", "confidence": .9}]
        action = AsyncMock(return_value=True)
        with (
            patch.object(processor.camera_watch_policy, "get", return_value={"gesture_control": True}),
            patch.object(processor.camera_vision_ai, "detect_gestures_jpeg", side_effect=[pose, None, None, pose]),
            patch.object(processor, "_gesture_action_callback", action),
        ):
            for _ in range(4):
                await state._detect_gestures(b"frame")
        action.assert_awaited_once_with("device", "Victory", b"frame")
        self.assertEqual(state.latest_gestures, pose)

    async def test_stream_transitions_and_reconnect(self):
        state = processor.CameraStreamState("device")
        policy = {**processor.camera_watch_policy.get(), "watch_fps": 2, "gesture_control": True}
        send = AsyncMock(return_value=True)
        with (
            patch.object(router.camera_processor, "state", AsyncMock(return_value=state)),
            patch.object(router.camera_watch_policy, "get", return_value=policy),
            patch.object(router, "_send_camera_control", send),
            patch.object(router.registry, "is_connected", return_value=True),
        ):
            await router._sync_stream("device")
            await router._sync_stream("device")
            self.assertEqual(send.await_count, 1)
            self.assertEqual(send.await_args.args[1]["fps"], 2)
            state.viewer_count, state.live_fps = 1, 8
            await router._sync_stream("device")
            self.assertEqual(send.await_args.args[1]["fps"], 8)
            state.viewer_count = 0
            await router._sync_stream("device")
            self.assertEqual(send.await_args.args[1]["fps"], 2)
            state.last_stream_request_ts = 0
            await router._sync_stream("device")
            self.assertEqual(send.await_count, 4)
            policy["gesture_control"] = False
            state.watch_sampling = 1
            await router._sync_stream("device")
            self.assertEqual(send.await_count, 4)
            state.watch_sampling = 0
            await router._sync_stream("device")
            self.assertEqual(send.await_args.args[1], {"type": "camera_stream_stop"})

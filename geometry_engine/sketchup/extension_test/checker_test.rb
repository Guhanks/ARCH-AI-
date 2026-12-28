# Runs the extension against a small stand-in for SketchUp. This proves that the code loads and that
# the comparison finds mistakes. It does NOT prove that it works in SketchUp.
#
#   docker run --rm --network none -v "<repo>/geometry_engine/sketchup:/s:ro" ruby:3.2-slim ruby /s/extension_test/checker_test.rb
require 'json'
require 'minitest/autorun'
require 'tmpdir'

ROOT = File.expand_path('../extension', __dir__)

# --- stand-ins, following ruby.sketchup.com ---
$loaded_files = []
def file_loaded?(path) = $loaded_files.include?(path)
def file_loaded(path) = $loaded_files << path
class Float
  def to_m = self * 0.0254
end
module Geom
  Point = Struct.new(:x, :y, :z)
  class BoundingBox
    attr_reader :min, :max
    def add(box)
      a = [@min, box.min].compact
      b = [@max, box.max].compact
      @min = Point.new(*%i[x y z].map { |k| a.map(&k).min })
      @max = Point.new(*%i[x y z].map { |k| b.map(&k).max })
    end
  end
end
Box = Struct.new(:min, :max)
class SketchupExtension
  attr_accessor :description, :version
  attr_reader :name, :path
  def initialize(name, path) = (@name, @path = name, path)
end
module Sketchup
  class Group
    attr_reader :bounds
    def initialize(attributes, size, at: [0, 0, 0], solid: true)
      @attributes, @size, @solid = attributes, size, solid
      low = at.map { |v| v / 0.0254 }
      @bounds = Box.new(Geom::Point.new(*low), Geom::Point.new(*low.zip(size).map { |a, s| a + s / 0.0254 }))
    end
    def manifold? = @solid
    def volume = @solid ? @size.reduce(:*) / 0.0254**3 : -1.0
    def get_attribute(dictionary, key) = dictionary == 'AIExteriorArchitect' ? @attributes[key] : nil
  end
  class ComponentInstance; end
  Model = Struct.new(:entities, :selection)
  class << self
    attr_accessor :active_model, :registered
    def version = 'stand-in'
    def register_extension(extension, _load) = self.registered = extension
    def require(path) = Kernel.require(File.join(ROOT, path))
  end
end
module UI
  Menu = Struct.new(:items) do
    def add_submenu(_name) = self
    def add_item(name, &block) = items[name] = block
  end
  class << self
    attr_accessor :chosen, :shown
    def menu(_name) = (@menu ||= Menu.new({}))
    def openpanel(*_args) = chosen
    def messagebox(text) = self.shown = text
  end
end
module Kernel
  alias real_require require
  def require(name) = %w[sketchup.rb extensions.rb].include?(name) || real_require(name)
end

load File.join(ROOT, 'aiea_checker.rb')
load File.join(ROOT, "#{Sketchup.registered.path}.rb")

class CheckerTest < Minitest::Test
  RECORD = {
    'model_id' => 'M-1', 'bounds_min' => [0.0, 0.0, 0.0], 'bounds_max' => [4.0, 3.0, 3.0],
    'components' => [
      { 'component_id' => 'WALL-1', 'component_type' => 'WALL', 'volume' => 4.0 * 0.2 * 3.0 },
      { 'component_id' => 'SLAB-G', 'component_type' => 'SLAB', 'volume' => 4.0 * 3.0 * 0.15 }
    ]
  }.freeze

  def wall(size: [4.0, 0.2, 3.0], id: 'WALL-1', type: 'WALL', **more)
    Sketchup::Group.new({ 'component_id' => id, 'component_type' => type, 'source_id' => 'W-1' }, size, **more)
  end

  def slab(**more)
    Sketchup::Group.new({ 'component_id' => 'SLAB-G', 'component_type' => 'SLAB' }, [4.0, 3.0, 0.15], **more)
  end

  def check(*parts, record: RECORD)
    Dir.mktmpdir do |folder|
      UI.chosen = File.join(folder, 'components.json')
      File.write(UI.chosen, record.is_a?(String) ? record : JSON.generate(record))
      Sketchup.active_model = Sketchup::Model.new([Object.new, *parts], [parts.first])
      UI.menu('').items['Check against the package...'].call
      report = File.join(folder, 'sketchup_check.json')
      return File.exist?(report) ? JSON.parse(File.read(report)) : nil
    end
  end

  def test_a_good_model_passes
    result = check(wall, slab)
    assert result['passed'], result['problems'].inspect
    assert_equal 2, result['components']
    assert_includes UI.shown, 'No differences'
  end

  def test_every_kind_of_mistake_is_reported
    {
      'missing' => [wall], 'twice' => [wall, wall, slab], 'not in the component list' => [wall, slab, wall(id: 'WALL-9')],
      'no component ID' => [wall, slab, wall(id: nil)], 'closed solid' => [wall(solid: false), slab],
      'volume' => [wall(size: [4.0, 0.2, 2.9]), slab], 'marked' => [wall(type: 'ROOF'), slab],
      'whole model' => [wall(at: [0.1, 0, 0]), slab]
    }.each do |words, parts|
      result = check(*parts)
      refute result['passed'], words
      assert(result['problems'].any? { |p| p.include?(words) }, "#{words}: #{result['problems']}")
    end
  end

  def test_an_empty_model_fails = refute(check['passed'])

  def test_a_wrong_file_is_explained
    assert_nil check(wall, record: '{"a": 1}')
    assert_includes UI.shown, 'not a component list'
    assert_nil check(wall, record: 'hello')
    assert_includes UI.shown, 'not a component list'
  end

  def test_details_of_the_selection
    Sketchup.active_model = Sketchup::Model.new([], [wall])
    UI.menu('').items['Show where the selected part comes from'].call
    assert_includes UI.shown, 'component id: WALL-1'
    assert_includes UI.shown, 'source id: W-1'
    Sketchup.active_model = Sketchup::Model.new([], [])
    UI.menu('').items['Show where the selected part comes from'].call
    assert_includes UI.shown, 'Select one part'
  end
end
